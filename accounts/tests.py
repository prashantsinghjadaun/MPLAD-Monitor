from django.test import TestCase
from django.urls import reverse

from mplad_monitor.test_helpers import make_users


class LoginTests(TestCase):
    def setUp(self):
        self.admin_user, self.staff_user = make_users()

    def test_login_success_creates_session(self):
        response = self.client.post(reverse("accounts:login"),
                                    {"username": "staff_t", "password": "pass12345", "remember_me": "on"})
        self.assertRedirects(response, reverse("dashboard:home"))
        self.assertIn("_auth_user_id", self.client.session)
        self.assertIn("login_time", self.client.session)

    def test_wrong_password(self):
        response = self.client.post(reverse("accounts:login"), {"username": "staff_t", "password": "wrong"})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_next_parameter(self):
        response = self.client.post(reverse("accounts:login") + "?next=/projects/",
                                    {"username": "staff_t", "password": "pass12345"})
        self.assertRedirects(response, "/projects/")

    def test_unsafe_next_ignored(self):
        response = self.client.post(reverse("accounts:login") + "?next=https://evil.example.com/",
                                    {"username": "staff_t", "password": "pass12345"})
        self.assertRedirects(response, reverse("dashboard:home"))

    def test_logout_requires_post(self):
        self.client.login(username="staff_t", password="pass12345")
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_roles_have_expected_permissions(self):
        self.assertTrue(self.admin_user.has_perm("anomalies.run_detection"))
        self.assertTrue(self.admin_user.has_perm("projects.delete_project"))
        self.assertTrue(self.staff_user.has_perm("projects.add_project"))
        self.assertFalse(self.staff_user.has_perm("projects.delete_project"))
        self.assertFalse(self.staff_user.has_perm("anomalies.resolve_anomaly"))

    def test_profile_page(self):
        self.client.login(username="staff_t", password="pass12345")
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, "Staff")
