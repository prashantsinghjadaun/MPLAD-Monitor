from django import forms

from mplad_monitor.form_utils import BootstrapFormMixin

from .models import Anomaly, DetectionSettings


class AnomalyFilterForm(BootstrapFormMixin, forms.Form):
    severity = forms.ChoiceField(required=False, choices=[("", "All severities")] + Anomaly.SEVERITY_CHOICES)
    status = forms.ChoiceField(required=False, choices=[("", "All statuses")] + Anomaly.STATUS_CHOICES)
    anomaly_type = forms.ChoiceField(required=False, label="Type",
                                     choices=[("", "All types")] + Anomaly.TYPE_CHOICES)


class ReviewForm(BootstrapFormMixin, forms.Form):
    remarks = forms.CharField(
        label="Review remarks",
        widget=forms.Textarea(attrs={"rows": 3, "placeholder": "What did you check, and what did you find?"}),
    )


class DetectionSettingsForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = DetectionSettings
        fields = [
            "overdue_medium_days",
            "overdue_high_days",
            "utilization_gap_medium",
            "utilization_gap_high",
            "outlier_z_threshold",
            "outlier_median_multiplier",
        ]
        widgets = {
            "outlier_z_threshold": forms.NumberInput(attrs={"step": "0.1", "min": "0.5"}),
            "outlier_median_multiplier": forms.NumberInput(attrs={"step": "0.1", "min": "1.0"}),
        }

    def clean(self):
        cleaned = super().clean()
        om = cleaned.get("overdue_medium_days")
        oh = cleaned.get("overdue_high_days")
        if om is not None and oh is not None and oh <= om:
            self.add_error("overdue_high_days", "High overdue threshold must be greater than Medium.")

        gm = cleaned.get("utilization_gap_medium")
        gh = cleaned.get("utilization_gap_high")
        if gm is not None and gh is not None and gh <= gm:
            self.add_error("utilization_gap_high", "High utilization gap threshold must be greater than Medium.")

        z = cleaned.get("outlier_z_threshold")
        if z is not None and z <= 0:
            self.add_error("outlier_z_threshold", "Z-score threshold must be greater than zero.")

        mult = cleaned.get("outlier_median_multiplier")
        if mult is not None and mult < 1.0:
            self.add_error("outlier_median_multiplier", "Median multiplier must be at least 1.0.")

        return cleaned
