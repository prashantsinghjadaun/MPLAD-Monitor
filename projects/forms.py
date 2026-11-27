from django import forms
from django.utils import timezone

from mplad_monitor.form_utils import BootstrapFormMixin

from .models import Project, ProgressUpdate


class DateInput(forms.DateInput):
    """Shows the browser's date picker."""
    input_type = "date"


class ProjectForm(BootstrapFormMixin, forms.ModelForm):
    """ModelForm: Django builds the form fields automatically from the Project model."""

    class Meta:
        model = Project
        fields = [
            "name", "description", "location", "district", "state", "implementing_agency",
            "allocated_budget", "start_date", "expected_completion_date",
            "actual_completion_date", "status", "progress_percentage",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "start_date": DateInput(format="%Y-%m-%d"),
            "expected_completion_date": DateInput(format="%Y-%m-%d"),
            "actual_completion_date": DateInput(format="%Y-%m-%d"),
        }
        labels = {
            "allocated_budget": "Allocated budget (₹)",
            "progress_percentage": "Progress (%)",
        }

    def clean(self):
        """Cross-field validation: checks that need more than one field."""
        cleaned_data = super().clean()
        start = cleaned_data.get("start_date")
        expected = cleaned_data.get("expected_completion_date")
        actual = cleaned_data.get("actual_completion_date")
        status = cleaned_data.get("status")

        if start and expected and expected <= start:
            self.add_error("expected_completion_date", "Expected completion must be after the start date.")
        if start and actual and actual < start:
            self.add_error("actual_completion_date", "Actual completion cannot be before the start date.")
        if actual and actual > timezone.localdate():
            self.add_error("actual_completion_date", "Actual completion date cannot be in the future.")
        if status == Project.STATUS_COMPLETED and not actual:
            self.add_error("actual_completion_date", "Enter the actual completion date for a completed project.")
        return cleaned_data


class ProgressUpdateForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = ProgressUpdate
        fields = ["progress_percentage", "update_date", "remarks"]
        widgets = {
            "update_date": DateInput(format="%Y-%m-%d"),
            "remarks": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {"progress_percentage": "New progress (%)"}

    def __init__(self, *args, project=None, **kwargs):
        # The view passes the project so we can compare with its current progress
        self.project = project
        super().__init__(*args, **kwargs)

    def clean_progress_percentage(self):
        """Field-level validation: runs for one field only."""
        value = self.cleaned_data["progress_percentage"]
        if value > 100:
            raise forms.ValidationError("Progress cannot be more than 100%.")
        if self.project and value < self.project.progress_percentage:
            raise forms.ValidationError(
                f"Progress cannot go down. Current progress is {self.project.progress_percentage}%."
            )
        return value

    def clean_update_date(self):
        value = self.cleaned_data["update_date"]
        if value > timezone.localdate():
            raise forms.ValidationError("Update date cannot be in the future.")
        if self.project and value < self.project.start_date:
            raise forms.ValidationError("Update date cannot be before the project start date.")
        return value


class ProjectFilterForm(BootstrapFormMixin, forms.Form):
    """Search and filter box on the project list page (GET form, not saved)."""

    q = forms.CharField(required=False, label="Search",
                        widget=forms.TextInput(attrs={"placeholder": "Name, location or agency"}))
    state = forms.ChoiceField(required=False)
    status = forms.ChoiceField(required=False,
                               choices=[("", "All statuses"), ("OVERDUE", "Overdue only")] + Project.STATUS_CHOICES)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Build the state dropdown from the states that exist in the database
        states = Project.objects.order_by("state").values_list("state", flat=True).distinct()
        self.fields["state"].choices = [("", "All states")] + [(s, s) for s in states]
