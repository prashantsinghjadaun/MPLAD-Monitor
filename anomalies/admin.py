from django.contrib import admin

from .models import Anomaly, DetectionSettings


@admin.register(Anomaly)
class AnomalyAdmin(admin.ModelAdmin):
    list_display = ("anomaly_type", "project", "severity", "status", "detected_at")
    list_filter = ("anomaly_type", "severity", "status")
    search_fields = ("project__name", "description")
    readonly_fields = ("detected_at",)


@admin.register(DetectionSettings)
class DetectionSettingsAdmin(admin.ModelAdmin):
    list_display = (
        "overdue_medium_days",
        "overdue_high_days",
        "utilization_gap_medium",
        "utilization_gap_high",
        "outlier_z_threshold",
        "outlier_median_multiplier",
        "updated_at",
    )
    readonly_fields = ("updated_at",)
