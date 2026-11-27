"""
Django settings for the MPLAD Project Monitoring System.

This is an ACADEMIC DEMONSTRATION project (INT253 - Web Development using Python).
It does not connect to any real government database or official MPLAD API.
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

from django.contrib.messages import constants as message_constants

# BASE_DIR points to the folder that contains manage.py
BASE_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Security settings
# NOTE: Defaults are suitable for local development only.
# Set DJANGO_SECRET_KEY, DJANGO_DEBUG=False, and ALLOWED_HOSTS in production.
# ---------------------------------------------------------------------------
_INSECURE_DEFAULT_KEY = "django-insecure-mplad-academic-demo-change-this-key-before-deployment"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", _INSECURE_DEFAULT_KEY)

DEBUG = os.environ.get("DJANGO_DEBUG", "True").lower() in ("1", "true", "yes")


def _env_list(name, default=""):
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


if DEBUG:
    ALLOWED_HOSTS = _env_list("ALLOWED_HOSTS", "127.0.0.1,localhost")
else:
    # Production: refuse to start with unsafe defaults.
    if SECRET_KEY.startswith("django-insecure-"):
        raise ImproperlyConfigured(
            "DJANGO_SECRET_KEY must be set to a unique secret value when DJANGO_DEBUG=False "
            "(the 'django-insecure-' default is not allowed)."
        )
    ALLOWED_HOSTS = _env_list("ALLOWED_HOSTS")
    if not ALLOWED_HOSTS:
        raise ImproperlyConfigured("ALLOWED_HOSTS must be set explicitly when DJANGO_DEBUG=False.")

    # HTTPS and cookie hardening (the app is expected to sit behind a TLS-terminating proxy)
    SECURE_SSL_REDIRECT = True
    SECURE_REDIRECT_EXEMPT = [r"^healthz/$"]   # load-balancer probes usually use plain HTTP
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    CSRF_TRUSTED_ORIGINS = _env_list("CSRF_TRUSTED_ORIGINS")   # e.g. https://mplad.example.com


# ---------------------------------------------------------------------------
# Installed applications
# The first six are Django's built-in apps; the last five are our own apps.
# ---------------------------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",          # users, groups, permissions
    "django.contrib.contenttypes",
    "django.contrib.sessions",      # session framework
    "django.contrib.messages",      # flash messages
    "django.contrib.staticfiles",   # CSS / JS / images
    # Our applications
    "accounts.apps.AccountsConfig",
    "projects.apps.ProjectsConfig",
    "finance.apps.FinanceConfig",
    "anomalies.apps.AnomaliesConfig",
    "dashboard.apps.DashboardConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",            # CSRF protection
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

if not DEBUG:
    # WhiteNoise serves collected static files in production (right after SecurityMiddleware).
    # In development Django's runserver serves static files itself.
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")

ROOT_URLCONF = "mplad_monitor.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        # Project-level templates folder (one sub-folder per app)
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                # Our own context processor: pending anomaly count for the navbar
                "dashboard.context_processors.pending_anomaly_count",
            ],
        },
    },
]

WSGI_APPLICATION = "mplad_monitor.wsgi.application"


# ---------------------------------------------------------------------------
# Database: SQLite by default; PostgreSQL when POSTGRES_DB is configured
# ---------------------------------------------------------------------------
if os.environ.get("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["POSTGRES_DB"],
            "USER": os.environ.get("POSTGRES_USER", "postgres"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }


# ---------------------------------------------------------------------------
# Password validation
# ---------------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


# ---------------------------------------------------------------------------
# Internationalisation
# ---------------------------------------------------------------------------
LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True


# ---------------------------------------------------------------------------
# Static files (CSS, JavaScript, images, fonts)
# All libraries (Bootstrap, Chart.js, icons, font) are stored locally in
# static/vendor so the project works without an internet connection.
# ---------------------------------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"   # target of "collectstatic"

# Hashed + compressed static files in production (run "collectstatic" first).
# Plain storage in development, so no manifest is needed locally or in tests.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG
            else "mplad_monitor.storage.StaticStorage"
        ),
    },
}

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# ---------------------------------------------------------------------------
# Email settings (console backend by default for offline/dev use)
# ---------------------------------------------------------------------------
EMAIL_BACKEND = os.environ.get(
    "DJANGO_EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend",
)
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "noreply@mplad-monitor.local")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# ---------------------------------------------------------------------------
# Authentication settings
# ---------------------------------------------------------------------------
LOGIN_URL = "accounts:login"               # where @login_required sends users
LOGIN_REDIRECT_URL = "dashboard:home"
LOGOUT_REDIRECT_URL = "accounts:login"

# Session lasts 8 hours unless the user unticks "Remember me"
SESSION_COOKIE_AGE = 60 * 60 * 8


# ---------------------------------------------------------------------------
# Messages framework: map Django's "error" tag to Bootstrap's "danger" class
# ---------------------------------------------------------------------------
MESSAGE_TAGS = {
    message_constants.ERROR: "danger",
}
