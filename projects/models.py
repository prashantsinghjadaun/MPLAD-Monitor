"""
Models for the projects app.

Project         - one development work sanctioned under the MPLAD scheme.
ProgressUpdate  - a dated record of how much work was completed (progress history).
"""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone


class Project(models.Model):
    # ----- Status choices (stored value, human-readable label) -----
    STATUS_NOT_STARTED = "NOT_STARTED"
    STATUS_ONGOING = "ONGOING"
    STATUS_ON_HOLD = "ON_HOLD"
    STATUS_COMPLETED = "COMPLETED"

    STATUS_CHOICES = [
        (STATUS_NOT_STARTED, "Not Started"),
        (STATUS_ONGOING, "Ongoing"),
        (STATUS_ON_HOLD, "On Hold"),
        (STATUS_COMPLETED, "Completed"),
    ]

    # ----- Basic information -----
    name = models.CharField(max_length=200)
    description = models.TextField()
    location = models.CharField(max_length=200, help_text="Village, ward or area")
    district = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    implementing_agency = models.CharField(max_length=200)

    # ----- Budget -----
    allocated_budget = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("1.00"))],
        help_text="Amount sanctioned for this work, in rupees",
    )

    # ----- Timeline -----
    start_date = models.DateField()
    expected_completion_date = models.DateField()
    actual_completion_date = models.DateField(null=True, blank=True)

    # ----- Progress -----
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_NOT_STARTED)
    progress_percentage = models.PositiveSmallIntegerField(
        default=0,
        validators=[MaxValueValidator(100)],
        help_text="Physical progress of the work, 0 to 100",
    )

    # ----- Record keeping -----
    # ForeignKey = many projects can be created by one user (One-to-Many)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,   # keep the project if the user is deleted
        null=True,
        blank=True,
        related_name="projects_created",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("projects:detail", args=[self.pk])

    # ------------------------------------------------------------------
    # Calculated values. These are NOT stored in the database; they are
    # calculated from the expenditure records whenever we need them, so
    # they can never go out of sync.
    # ------------------------------------------------------------------
    def total_expenditure(self):
        """Sum of all expenditure amounts recorded against this project."""
        result = self.expenditures.aggregate(total=Sum("amount"))
        return result["total"] or Decimal("0.00")

    def remaining_budget(self):
        return self.allocated_budget - self.total_expenditure()

    def utilization_percentage(self):
        """Percentage of the allocated budget that has been spent."""
        if not self.allocated_budget:
            return 0
        percent = (self.total_expenditure() / self.allocated_budget) * 100
        return round(float(percent), 1)

    def is_overdue(self):
        """A project is overdue if its deadline has passed and it is not completed."""
        today = timezone.localdate()
        return self.status != self.STATUS_COMPLETED and self.expected_completion_date < today

    def days_overdue(self):
        if not self.is_overdue():
            return 0
        return (timezone.localdate() - self.expected_completion_date).days

    def status_badge_class(self):
        """Bootstrap colour used to display the status badge."""
        colours = {
            self.STATUS_NOT_STARTED: "secondary",
            self.STATUS_ONGOING: "primary",
            self.STATUS_ON_HOLD: "warning",
            self.STATUS_COMPLETED: "success",
        }
        return colours.get(self.status, "secondary")


class ProgressUpdate(models.Model):
    """One entry in a project's progress history."""

    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,          # delete history when the project is deleted
        related_name="progress_updates",   # project.progress_updates.all()
    )
    progress_percentage = models.PositiveSmallIntegerField(validators=[MaxValueValidator(100)])
    remarks = models.TextField(help_text="What work was completed since the last update?")
    update_date = models.DateField(default=timezone.localdate)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="progress_updates",
    )

    class Meta:
        ordering = ["-update_date", "-id"]

    def __str__(self):
        return f"{self.project.name} - {self.progress_percentage}% on {self.update_date}"
