"""
Models for the finance app.

Expenditure - one payment / bill recorded against a project.
"""

from django.conf import settings
from django.db import models

from projects.models import Project


class Expenditure(models.Model):
    CATEGORY_CHOICES = [
        ("MATERIAL", "Material"),
        ("LABOUR", "Labour"),
        ("EQUIPMENT", "Equipment"),
        ("ADMINISTRATIVE", "Administrative"),
        ("OTHER", "Other"),
    ]

    # One project has many expenditures (One-to-Many relationship)
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="expenditures",   # project.expenditures.all()
    )
    # No validator here on purpose: the FORM blocks amounts <= 0, and the
    # anomaly engine detects any invalid amounts that reach the database
    # in other ways (imports, shell, old records).
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    expenditure_date = models.DateField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, default="MATERIAL")
    vendor_name = models.CharField(max_length=200)
    bill_number = models.CharField(max_length=50, help_text="Invoice or bill reference number")
    bill_attachment = models.FileField(
        upload_to="bills/%Y/%m/",
        null=True,
        blank=True,
        help_text="Optional supporting bill or receipt (PDF, JPG, PNG; max 5 MB).",
    )
    description = models.TextField(blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="expenditures_recorded",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-expenditure_date", "-id"]

    def __str__(self):
        return f"₹{self.amount} - {self.vendor_name} ({self.bill_number})"
