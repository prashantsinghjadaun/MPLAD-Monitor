from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from mplad_monitor.test_helpers import TODAY, make_expenditure, make_project, make_users
from projects.templatetags.mplad_extras import inr

from .forms import ProgressUpdateForm, ProjectForm
from .models import Project


class ProjectCalculationTests(TestCase):
    def test_budget_calculations(self):
        project = make_project(allocated_budget=Decimal("200000"))
        make_expenditure(project, 50000, bill_number="1")
        make_expenditure(project, 30000, bill_number="2")
        self.assertEqual(project.total_expenditure(), Decimal("80000"))
        self.assertEqual(project.remaining_budget(), Decimal("120000"))
        self.assertEqual(project.utilization_percentage(), 40.0)

    def test_no_expenditure_means_zero(self):
        project = make_project()
        self.assertEqual(project.total_expenditure(), 0)
        self.assertEqual(project.utilization_percentage(), 0)

    def test_overdue(self):
        late = make_project(expected_completion_date=TODAY - timedelta(days=3))
        self.assertTrue(late.is_overdue())
        self.assertEqual(late.days_overdue(), 3)
        self.assertFalse(make_project().is_overdue())


class InrFilterTests(TestCase):
    def test_indian_grouping(self):
        self.assertEqual(inr(1250000), "₹12,50,000")
        self.assertEqual(inr(999), "₹999")
        self.assertEqual(inr(-45000), "-₹45,000")
        self.assertEqual(inr(123456789), "₹12,34,56,789")


class ProjectFormTests(TestCase):
    def form_data(self, **overrides):
        data = {
            "name": "New hall", "description": "Hall", "location": "Ward 2", "district": "Gaya",
            "state": "Bihar", "implementing_agency": "DRDA", "allocated_budget": "500000",
            "start_date": TODAY, "expected_completion_date": TODAY + timedelta(days=200),
            "status": "NOT_STARTED", "progress_percentage": 0,
        }
        data.update(overrides)
        return data

    def test_valid_form(self):
        self.assertTrue(ProjectForm(data=self.form_data()).is_valid())

    def test_deadline_before_start_rejected(self):
        form = ProjectForm(data=self.form_data(expected_completion_date=TODAY - timedelta(days=1)))
        self.assertIn("expected_completion_date", form.errors)

    def test_completed_needs_actual_date(self):
        form = ProjectForm(data=self.form_data(status="COMPLETED", progress_percentage=100))
        self.assertIn("actual_completion_date", form.errors)

    def test_budget_must_be_positive(self):
        self.assertIn("allocated_budget", ProjectForm(data=self.form_data(allocated_budget="0")).errors)

    def test_progress_over_100_rejected(self):
        self.assertIn("progress_percentage", ProjectForm(data=self.form_data(progress_percentage=150)).errors)


class ProgressFormTests(TestCase):
    def test_progress_cannot_go_down(self):
        project = make_project(progress_percentage=60)
        form = ProgressUpdateForm(data={"progress_percentage": 40, "update_date": TODAY, "remarks": "x"}, project=project)
        self.assertIn("progress_percentage", form.errors)

    def test_future_date_rejected(self):
        project = make_project()
        form = ProgressUpdateForm(data={"progress_percentage": 70, "update_date": TODAY + timedelta(days=2),
                                        "remarks": "x"}, project=project)
        self.assertIn("update_date", form.errors)


class ProjectViewTests(TestCase):
    def setUp(self):
        self.admin_user, self.staff_user = make_users()
        self.project = make_project()

    def test_login_required(self):
        response = self.client.get(reverse("projects:list"))
        self.assertRedirects(response, reverse("accounts:login") + "?next=" + reverse("projects:list"))

    def test_list_search_and_filter(self):
        make_project(name="Solar lights", state="Kerala")
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.get(reverse("projects:list"), {"q": "solar"})
        self.assertEqual(response.context["result_count"], 1)
        response = self.client.get(reverse("projects:list"), {"state": "Punjab"})
        self.assertEqual(response.context["result_count"], 1)

    def test_create_sets_created_by(self):
        self.client.login(username="staff_t", password="pass12345")
        data = ProjectFormTests().form_data(name="Created in test")
        response = self.client.post(reverse("projects:create"), data)
        project = Project.objects.get(name="Created in test")
        self.assertRedirects(response, reverse("projects:detail", args=[project.pk]))
        self.assertEqual(project.created_by, self.staff_user)

    def test_update(self):
        self.client.login(username="staff_t", password="pass12345")
        data = ProjectFormTests().form_data(name="Renamed")
        self.client.post(reverse("projects:update", args=[self.project.pk]), data)
        self.project.refresh_from_db()
        self.assertEqual(self.project.name, "Renamed")

    def test_staff_cannot_delete(self):
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.post(reverse("projects:delete", args=[self.project.pk]))
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Project.objects.filter(pk=self.project.pk).exists())

    def test_admin_can_delete_and_cascade(self):
        make_expenditure(self.project, 1000)
        self.client.login(username="admin_t", password="pass12345")
        self.client.post(reverse("projects:delete", args=[self.project.pk]))
        self.assertFalse(Project.objects.exists())

    def test_progress_update_changes_project(self):
        self.client.login(username="staff_t", password="pass12345")
        self.client.post(reverse("projects:progress", args=[self.project.pk]),
                         {"progress_percentage": 75, "update_date": TODAY, "remarks": "Roof done"})
        self.project.refresh_from_db()
        self.assertEqual(self.project.progress_percentage, 75)
        self.assertEqual(self.project.progress_updates.count(), 1)

    def test_detail_saves_recently_viewed_in_session(self):
        self.client.login(username="staff_t", password="pass12345")
        self.client.get(reverse("projects:detail", args=[self.project.pk]))
        self.assertEqual(self.client.session["recently_viewed"], [self.project.pk])

    def test_export_csv_respects_filter_and_requires_login(self):
        self.assertEqual(self.client.get(reverse("projects:export_csv")).status_code, 302)
        make_project(name="Solar lights", state="Kerala")
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.get(reverse("projects:export_csv"), {"state": "Kerala"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        body = response.content.decode("utf-8")
        self.assertIn("Solar lights", body)
        self.assertNotIn("Test Road", body)
