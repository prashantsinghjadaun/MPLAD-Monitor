"""
Models for the anomalies app.

Anomaly - one potential problem found by the rule engine (anomalies/detection.py).
An anomaly is NOT proof of fraud. It is a record that requires human verification.
"""

from django.conf import settings
from django.db import models

from finance.models import Expenditure
from projects.models import Project


class Anomaly(models.Model):
    # ----- The seven types of rule in our detection engine -----
    TYPE_BUDGET_OVERRUN = "BUDGET_OVERRUN"
    TYPE_DUPLICATE = "DUPLICATE_RECORD"
    TYPE_OVERDUE = "OVERDUE_PROJECT"
    TYPE_INVALID_EXPENDITURE = "INVALID_EXPENDITURE"
    TYPE_INCONSISTENT_DATA = "INCONSISTENT_DATA"
    TYPE_SUSPICIOUS_UTILIZATION = "SUSPICIOUS_UTILIZATION"
    TYPE_STATISTICAL_OUTLIER = "STATISTICAL_OUTLIER"

    TYPE_CHOICES = [
        (TYPE_BUDGET_OVERRUN, "Budget Overrun"),
        (TYPE_DUPLICATE, "Potential Duplicate Record"),
        (TYPE_OVERDUE, "Overdue Project"),
        (TYPE_INVALID_EXPENDITURE, "Invalid Expenditure"),
        (TYPE_INCONSISTENT_DATA, "Inconsistent Data"),
        (TYPE_SUSPICIOUS_UTILIZATION, "Suspicious Utilization"),
        (TYPE_STATISTICAL_OUTLIER, "Statistical Outlier"),
    ]

    SEVERITY_LOW = "LOW"
    SEVERITY_MEDIUM = "MEDIUM"
    SEVERITY_HIGH = "HIGH"
    SEVERITY_CHOICES = [
        (SEVERITY_LOW, "Low"),
        (SEVERITY_MEDIUM, "Medium"),
        (SEVERITY_HIGH, "High"),
    ]

    STATUS_PENDING = "PENDING"
    STATUS_REVIEWED = "REVIEWED"
    STATUS_RESOLVED = "RESOLVED"
    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_REVIEWED, "Reviewed"),
        (STATUS_RESOLVED, "Resolved"),
    ]

    project = models.ForeignKey(Project, on_delete=models.CASCADE, related_name="anomalies")
    # Only filled in when the problem is about one specific expenditure
    expenditure = models.ForeignKey(
        Expenditure,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="anomalies",
    )
    anomaly_type = models.CharField(max_length=30, choices=TYPE_CHOICES)
    description = models.TextField()
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_PENDING)
    detected_at = models.DateTimeField(auto_now_add=True)

    # ----- Human review -----
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="anomalies_reviewed",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    review_remarks = models.TextField(blank=True)

    class Meta:
        ordering = ["-detected_at", "-id"]
        verbose_name_plural = "anomalies"
        # Custom permissions, in addition to Django's default add/change/delete/view
        permissions = [
            ("run_detection", "Can run the anomaly detection engine"),
            ("review_anomaly", "Can mark an anomaly as reviewed"),
            ("resolve_anomaly", "Can mark an anomaly as resolved"),
        ]

    def __str__(self):
        return f"{self.get_anomaly_type_display()} - {self.project.name}"

    def severity_badge_class(self):
        return {"LOW": "info", "MEDIUM": "warning", "HIGH": "danger"}.get(self.severity, "secondary")

    def status_badge_class(self):
        return {"PENDING": "danger", "REVIEWED": "warning", "RESOLVED": "success"}.get(self.status, "secondary")


class DetectionSettings(models.Model):
    """Singleton configuration for anomaly detection thresholds."""

    overdue_medium_days = models.PositiveIntegerField(
        default=30,
        help_text="Overdue days before Medium severity is triggered.",
    )
    overdue_high_days = models.PositiveIntegerField(
        default=90,
        help_text="Overdue days before High severity is triggered.",
    )
    utilization_gap_medium = models.PositiveIntegerField(
        default=30,
        help_text="Budget-vs-progress gap (percentage points) for Medium severity.",
    )
    utilization_gap_high = models.PositiveIntegerField(
        default=50,
        help_text="Budget-vs-progress gap (percentage points) for High severity.",
    )
    outlier_z_threshold = models.FloatField(
        default=2.5,
        help_text="Minimum z-score within an expenditure category to flag a statistical outlier.",
    )
    outlier_median_multiplier = models.FloatField(
        default=3.0,
        help_text="Minimum multiple of the category median to flag a statistical outlier.",
    )
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="detection_settings_updated",
    )

    class Meta:
        verbose_name = "Detection settings"
        verbose_name_plural = "Detection settings"

    def __str__(self):
        return "Anomaly Detection Thresholds"

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj
