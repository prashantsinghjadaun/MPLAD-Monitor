from django.urls import path

from . import views

app_name = "anomalies"

urlpatterns = [
    path("", views.anomaly_list, name="list"),
    path("export/", views.anomaly_export_csv, name="export_csv"),
    path("run/", views.run_detection, name="run"),
    path("settings/", views.detection_settings, name="settings"),
    path("<int:pk>/", views.anomaly_detail, name="detail"),
    path("<int:pk>/update/", views.anomaly_update_status, name="update_status"),
]
