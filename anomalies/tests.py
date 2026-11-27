"""
Tests for the rule engine: one test class per rule.
Run with:  python manage.py test
"""

from datetime import timedelta
from io import StringIO

from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from mplad_monitor.test_helpers import TODAY, make_expenditure, make_project, make_users
from projects.models import Project

from . import detection
from .forms import DetectionSettingsForm
from .models import Anomaly, DetectionSettings


class BudgetOverrunRuleTests(TestCase):
    def test_flags_project_spending_more_than_budget(self):
        project = make_project(progress_percentage=100)
        make_expenditure(project, 120000)
        self.assertEqual(detection.check_budget_overrun(), 1)
        anomaly = Anomaly.objects.get()
        self.assertEqual(anomaly.anomaly_type, Anomaly.TYPE_BUDGET_OVERRUN)
        self.assertEqual(anomaly.severity, Anomaly.SEVERITY_HIGH)

    def test_ignores_project_within_budget(self):
        make_expenditure(make_project(), 90000)
        self.assertEqual(detection.check_budget_overrun(), 0)


class DuplicateRuleTests(TestCase):
    def test_same_bill_number_is_high(self):
        project = make_project()
        make_expenditure(project, 5000, days_ago=20, bill_number="X-1")
        second = make_expenditure(project, 5000, days_ago=5, bill_number="X-1")
        self.assertEqual(detection.check_duplicate_expenditures(), 1)
        anomaly = Anomaly.objects.get()
        self.assertEqual(anomaly.expenditure, second)          # the later record is flagged
        self.assertEqual(anomaly.severity, Anomaly.SEVERITY_HIGH)

    def test_same_amount_date_vendor_is_medium(self):
        project = make_project()
        make_expenditure(project, 7000, days_ago=3, bill_number="A")
        make_expenditure(project, 7000, days_ago=3, bill_number="B")
        self.assertEqual(detection.check_duplicate_expenditures(), 1)
        self.assertEqual(Anomaly.objects.get().severity, Anomaly.SEVERITY_MEDIUM)

    def test_same_bill_in_different_projects_is_not_duplicate(self):
        make_expenditure(make_project(), 5000, bill_number="X-1")
        make_expenditure(make_project(name="Other"), 6000, bill_number="X-1")
        self.assertEqual(detection.check_duplicate_expenditures(), 0)


class OverdueRuleTests(TestCase):
    def test_severity_depends_on_days_late(self):
        make_project(name="A", expected_completion_date=TODAY - timedelta(days=10))
        make_project(name="B", expected_completion_date=TODAY - timedelta(days=45))
        make_project(name="C", expected_completion_date=TODAY - timedelta(days=120))
        self.assertEqual(detection.check_overdue_projects(), 3)
        severities = dict(Anomaly.objects.values_list("project__name", "severity"))
        self.assertEqual(severities, {"A": "LOW", "B": "MEDIUM", "C": "HIGH"})

    def test_completed_projects_are_never_overdue(self):
        make_project(status=Project.STATUS_COMPLETED, progress_percentage=100,
                     expected_completion_date=TODAY - timedelta(days=50),
                     actual_completion_date=TODAY - timedelta(days=60))
        self.assertEqual(detection.check_overdue_projects(), 0)


class InvalidExpenditureRuleTests(TestCase):
    def test_negative_future_and_early_dates_are_flagged(self):
        project = make_project()
        make_expenditure(project, -500, bill_number="neg")
        make_expenditure(project, 500, days_ago=-5, bill_number="future")
        make_expenditure(project, 500, days_ago=150, bill_number="early")   # project started 100 days ago
        self.assertEqual(detection.check_invalid_expenditures(), 3)

    def test_valid_expenditure_not_flagged(self):
        make_expenditure(make_project(), 500)
        self.assertEqual(detection.check_invalid_expenditures(), 0)


class InconsistentDataRuleTests(TestCase):
    def test_completed_with_low_progress(self):
        make_project(status=Project.STATUS_COMPLETED, progress_percentage=60,
                     actual_completion_date=TODAY - timedelta(days=1))
        self.assertEqual(detection.check_inconsistent_data(), 1)

    def test_not_started_with_expenditure(self):
        project = make_project(status=Project.STATUS_NOT_STARTED, progress_percentage=0)
        make_expenditure(project, 1000)
        self.assertEqual(detection.check_inconsistent_data(), 1)
        self.assertIn("Not Started", Anomaly.objects.get().description)

    def test_many_problems_become_one_anomaly(self):
        make_project(status=Project.STATUS_COMPLETED, progress_percentage=60)   # 2 problems
        self.assertEqual(detection.check_inconsistent_data(), 1)

    def test_consistent_project_not_flagged(self):
        make_project()
        self.assertEqual(detection.check_inconsistent_data(), 0)


class SuspiciousUtilizationRuleTests(TestCase):
    def test_gap_thresholds(self):
        medium = make_project(name="Medium", progress_percentage=30)
        make_expenditure(medium, 65000)                 # 65% spent, gap 35
        high = make_project(name="High", progress_percentage=20)
        make_expenditure(high, 80000)                   # 80% spent, gap 60
        fine = make_project(name="Fine", progress_percentage=50)
        make_expenditure(fine, 60000)                   # 60% spent, gap 10
        self.assertEqual(detection.check_suspicious_utilization(), 2)
        severities = dict(Anomaly.objects.values_list("project__name", "severity"))
        self.assertEqual(severities, {"Medium": "MEDIUM", "High": "HIGH"})


class DeduplicationTests(TestCase):
    def test_running_twice_does_not_duplicate(self):
        project = make_project(expected_completion_date=TODAY - timedelta(days=5))
        make_expenditure(project, 150000)
        first = detection.run_all_rules()["total"]
        second = detection.run_all_rules()["total"]
        self.assertGreater(first, 0)
        self.assertEqual(second, 0)

    def test_resolved_problem_still_in_data_is_flagged_again(self):
        make_project(expected_completion_date=TODAY - timedelta(days=5))
        detection.check_overdue_projects()
        Anomaly.objects.update(status=Anomaly.STATUS_RESOLVED)
        self.assertEqual(detection.check_overdue_projects(), 1)


class AnomalyViewTests(TestCase):
    def setUp(self):
        self.admin_user, self.staff_user = make_users()
        make_project(expected_completion_date=TODAY - timedelta(days=5))
        detection.run_all_rules()
        self.anomaly = Anomaly.objects.first()

    def test_staff_cannot_run_detection(self):
        self.client.login(username="staff_t", password="pass12345")
        self.assertEqual(self.client.get(reverse("anomalies:run")).status_code, 403)

    def test_admin_can_run_detection(self):
        self.client.login(username="admin_t", password="pass12345")
        response = self.client.post(reverse("anomalies:run"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("last_detection", self.client.session)

    def test_staff_can_review_but_not_resolve(self):
        self.client.login(username="staff_t", password="pass12345")
        url = reverse("anomalies:update_status", args=[self.anomaly.pk])
        self.client.post(url, {"action": "review", "remarks": "Checked site"})
        self.anomaly.refresh_from_db()
        self.assertEqual(self.anomaly.status, Anomaly.STATUS_REVIEWED)
        self.assertEqual(self.anomaly.reviewed_by, self.staff_user)
        response = self.client.post(url, {"action": "resolve", "remarks": "Done"})
        self.assertEqual(response.status_code, 403)

    def test_admin_can_resolve(self):
        self.client.login(username="admin_t", password="pass12345")
        url = reverse("anomalies:update_status", args=[self.anomaly.pk])
        self.client.post(url, {"action": "resolve", "remarks": "Verified bills"})
        self.anomaly.refresh_from_db()
        self.assertEqual(self.anomaly.status, Anomaly.STATUS_RESOLVED)

    def test_remarks_are_required(self):
        self.client.login(username="admin_t", password="pass12345")
        url = reverse("anomalies:update_status", args=[self.anomaly.pk])
        self.client.post(url, {"action": "resolve", "remarks": ""})
        self.anomaly.refresh_from_db()
        self.assertEqual(self.anomaly.status, Anomaly.STATUS_PENDING)

    def test_list_filters_by_severity(self):
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.get(reverse("anomalies:list"), {"severity": "HIGH"})
        self.assertEqual(response.context["result_count"], 0)   # only a Low overdue exists

    def test_export_csv_respects_filter(self):
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.get(reverse("anomalies:export_csv"), {"severity": "LOW"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn("Overdue Project", response.content.decode("utf-8"))


class ConfigurableThresholdsAndAlertsTests(TestCase):
    def setUp(self):
        self.admin_user, self.staff_user = make_users()
        self.admin_user.email = "admin@example.com"
        self.admin_user.save()

    def test_staff_cannot_access_settings(self):
        self.client.login(username="staff_t", password="pass12345")
        self.assertEqual(self.client.get(reverse("anomalies:settings")).status_code, 403)

    def test_admin_can_update_thresholds_and_rules_use_them(self):
        self.client.login(username="admin_t", password="pass12345")
        response = self.client.post(reverse("anomalies:settings"), {
            "overdue_medium_days": 5,
            "overdue_high_days": 15,
            "utilization_gap_medium": 20,
            "utilization_gap_high": 40,
            "outlier_z_threshold": 2.5,
            "outlier_median_multiplier": 3.0,
        })
        self.assertRedirects(response, reverse("anomalies:run"))
        make_project(expected_completion_date=TODAY - timedelta(days=20))
        detection.check_overdue_projects()
        self.assertEqual(Anomaly.objects.get().severity, Anomaly.SEVERITY_HIGH)

    def test_settings_form_validates_ordering(self):
        form = DetectionSettingsForm(data={
            "overdue_medium_days": 50,
            "overdue_high_days": 30,
            "utilization_gap_medium": 40,
            "utilization_gap_high": 20,
            "outlier_z_threshold": 2.5,
            "outlier_median_multiplier": 3.0,
        })
        self.assertIn("overdue_high_days", form.errors)
        self.assertIn("utilization_gap_high", form.errors)

    def test_statistical_outlier_rule(self):
        project = make_project(allocated_budget="10000000")
        for i in range(10):
            make_expenditure(project, 1000 + i * 10, days_ago=i + 1, bill_number=f"N-{i}", category="MATERIAL")
        outlier = make_expenditure(project, 100000, days_ago=2, bill_number="OUT-1", category="MATERIAL")
        self.assertEqual(detection.check_statistical_outliers(), 1)
        anomaly = Anomaly.objects.get(anomaly_type=Anomaly.TYPE_STATISTICAL_OUTLIER)
        self.assertEqual(anomaly.expenditure, outlier)

    def test_run_detection_command_and_admin_email_alert(self):
        make_project(expected_completion_date=TODAY - timedelta(days=120))
        out = StringIO()
        call_command("run_detection", stdout=out)
        self.assertIn("Detection complete:", out.getvalue())
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("High-Severity Anomaly Alert", mail.outbox[0].subject)
        self.assertEqual(mail.outbox[0].to, ["admin@example.com"])
