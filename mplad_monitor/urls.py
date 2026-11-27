"""
Root URL configuration.

Each app has its own urls.py, and we connect them here with include().
The "namespace" lets templates use names like {% url 'projects:list' %}.
"""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from . import api_views

# Customise the Django admin panel headings
admin.site.site_header = "MPLAD Monitor Administration"
admin.site.site_title = "MPLAD Monitor Admin"
admin.site.index_title = "Data management"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("accounts.urls", namespace="accounts")),
    path("projects/", include("projects.urls", namespace="projects")),
    path("finance/", include("finance.urls", namespace="finance")),
    path("anomalies/", include("anomalies.urls", namespace="anomalies")),
    path("healthz/", api_views.healthz, name="healthz"),
    path("api/projects/", api_views.api_projects, name="api_projects"),
    path("api/anomalies/", api_views.api_anomalies, name="api_anomalies"),
    path("api/dashboard/summary/", api_views.api_dashboard_summary, name="api_dashboard_summary"),
    path("", include("dashboard.urls", namespace="dashboard")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
