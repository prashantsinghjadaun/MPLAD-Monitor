"""Tests for production hardening: healthz, settings guards and the seed_data guard."""

import os
import subprocess
import sys
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.utils import OperationalError
from django.test import TestCase, override_settings
from django.urls import reverse

BASE_DIR = Path(__file__).resolve().parent.parent


class HealthzTests(TestCase):
    def test_healthz_ok_without_login(self):
        response = self.client.get(reverse("healthz"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_healthz_503_when_database_down(self):
        with mock.patch("mplad_monitor.api_views.connection.cursor", side_effect=OperationalError("down")):
            response = self.client.get(reverse("healthz"))
        self.assertEqual(response.status_code, 503)

    def test_healthz_rejects_post(self):
        self.assertEqual(self.client.post(reverse("healthz")).status_code, 405)


class SeedDataGuardTests(TestCase):
    @override_settings(DEBUG=False)
    def test_refuses_when_debug_off(self):
        with self.assertRaises(CommandError):
            call_command("seed_data", stdout=StringIO())

    @override_settings(DEBUG=False)
    def test_force_allows_seeding_when_debug_off(self):
        call_command("seed_data", "--force", "--no-detect", stdout=StringIO())
        from projects.models import Project
        self.assertEqual(Project.objects.count(), 20)


class ProductionSettingsTests(TestCase):
    """Import settings in a clean subprocess with different environments."""

    def load(self, **env):
        base = {k: v for k, v in os.environ.items()
                if k not in ("DJANGO_DEBUG", "DJANGO_SECRET_KEY", "ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS")}
        base.update(env)
        return subprocess.run(
            [sys.executable, "-c",
             "import mplad_monitor.settings as s; print(getattr(s, 'SECURE_SSL_REDIRECT', False), getattr(s, 'SESSION_COOKIE_SECURE', False), "
             "getattr(s, 'SECURE_HSTS_SECONDS', 0), s.ALLOWED_HOSTS, getattr(s, 'CSRF_TRUSTED_ORIGINS', []))"],
            cwd=BASE_DIR, env=base, capture_output=True, text=True,
        )

    def test_debug_false_requires_secret_key(self):
        result = self.load(DJANGO_DEBUG="False", ALLOWED_HOSTS="example.com")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY", result.stderr)

    def test_debug_false_rejects_insecure_key(self):
        result = self.load(DJANGO_DEBUG="False", ALLOWED_HOSTS="example.com",
                           DJANGO_SECRET_KEY="django-insecure-abc")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ImproperlyConfigured", result.stderr)

    def test_debug_false_requires_allowed_hosts(self):
        result = self.load(DJANGO_DEBUG="False", DJANGO_SECRET_KEY="real-key")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ALLOWED_HOSTS", result.stderr)

    def test_debug_false_enables_https_hardening(self):
        result = self.load(DJANGO_DEBUG="False", DJANGO_SECRET_KEY="real-key", ALLOWED_HOSTS="example.com",
                           CSRF_TRUSTED_ORIGINS="https://example.com")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(),
                         "True True 31536000 ['example.com'] ['https://example.com']")

    def test_debug_true_has_no_hardening(self):
        result = self.load(DJANGO_DEBUG="True")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.startswith("False False"))
