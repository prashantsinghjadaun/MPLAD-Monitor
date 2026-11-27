from datetime import timedelta
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from anomalies.models import Anomaly
from mplad_monitor.test_helpers import TODAY, make_expenditure, make_project, make_users
from projects.models import Project


class DashboardTests(TestCase):
    def setUp(self):
        make_users()
        self.client.login(username="staff_t", password="pass12345")

    def test_totals(self):
        a = make_project(allocated_budget=Decimal("100000"))
        make_project(name="B", allocated_budget=Decimal("50000"), expected_completion_date=TODAY - timedelta(days=2))
        make_expenditure(a, 30000)
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.context["total_projects"], 2)
        self.assertEqual(response.context["delayed_projects"], 1)
        self.assertEqual(response.context["total_allocated"], Decimal("150000"))
        self.assertEqual(response.context["total_spent"], Decimal("30000"))
        self.assertEqual(response.context["remaining"], Decimal("120000"))
        self.assertEqual(response.context["spent_percent"], 20.0)

    def test_empty_database_works(self):
        response = self.client.get(reverse("dashboard:home"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["spent_percent"], 0)

    def test_reports_page(self):
        make_expenditure(make_project(), 1000)
        response = self.client.get(reverse("dashboard:reports"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["state_summary"][0]["spent"], Decimal("1000"))

    def test_reports_export_csv(self):
        make_expenditure(make_project(), 1000)
        response = self.client.get(reverse("dashboard:reports_export_csv"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn("Punjab", response.content.decode("utf-8"))


class ApiEndpointTests(TestCase):
    def setUp(self):
        make_users()
        self.project = make_project(name="API Bridge", state="Kerala")
        make_expenditure(self.project, 25000)

    def test_api_requires_login(self):
        for url_name in ("api_projects", "api_anomalies", "api_dashboard_summary"):
            self.assertEqual(self.client.get(reverse(url_name)).status_code, 302)

    def test_api_endpoints_return_json(self):
        self.client.login(username="staff_t", password="pass12345")

        proj_res = self.client.get(reverse("api_projects"), {"state": "Kerala"})
        self.assertEqual(proj_res.status_code, 200)
        proj_data = proj_res.json()
        self.assertEqual(proj_data["count"], 1)
        self.assertEqual(proj_data["results"][0]["name"], "API Bridge")

        anom_res = self.client.get(reverse("api_anomalies"))
        self.assertEqual(anom_res.status_code, 200)
        self.assertIn("results", anom_res.json())

        sum_res = self.client.get(reverse("api_dashboard_summary"))
        self.assertEqual(sum_res.status_code, 200)
        self.assertEqual(sum_res.json()["total_projects"], 1)
        self.assertEqual(sum_res.json()["total_spent"], 25000.0)


class SeedDataTests(TestCase):
    """The demo data command must create the expected anomalies, one for each planted problem."""

    def test_seed_data(self):
        from io import StringIO
        call_command("seed_data", "--force", stdout=StringIO())  # test runner forces DEBUG=False
        self.assertEqual(Project.objects.count(), 20)
        counts = {t: Anomaly.objects.filter(anomaly_type=t).count() for t, _ in Anomaly.TYPE_CHOICES}
        self.assertEqual(counts, {
            "BUDGET_OVERRUN": 1, "DUPLICATE_RECORD": 2, "OVERDUE_PROJECT": 3,
            "INVALID_EXPENDITURE": 3, "INCONSISTENT_DATA": 3, "SUSPICIOUS_UTILIZATION": 2,
            "STATISTICAL_OUTLIER": 2,
        })
