import os

from django import forms
from django.utils import timezone

from mplad_monitor.form_utils import BootstrapFormMixin
from projects.forms import DateInput
from projects.models import Project

from .models import Expenditure

ALLOWED_BILL_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png"}
MAX_BILL_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB


class ExpenditureForm(BootstrapFormMixin, forms.ModelForm):
    class Meta:
        model = Expenditure
        fields = ["project", "amount", "expenditure_date", "category",
                  "vendor_name", "bill_number", "bill_attachment", "description"]
        widgets = {
            "expenditure_date": DateInput(format="%Y-%m-%d"),
            "description": forms.Textarea(attrs={"rows": 2}),
            "amount": forms.NumberInput(attrs={"step": "0.01", "min": "0.01"}),
        }
        labels = {"amount": "Amount (₹)", "bill_attachment": "Supporting bill / receipt"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = Project.objects.order_by("name")

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount <= 0:
            raise forms.ValidationError("Amount must be greater than zero.")
        return amount

    def clean_bill_attachment(self):
        attachment = self.cleaned_data.get("bill_attachment")
        if not attachment:
            return attachment
        ext = os.path.splitext(attachment.name)[1].lower()
        if ext not in ALLOWED_BILL_EXTENSIONS:
            raise forms.ValidationError("Unsupported file type. Upload a PDF, JPG, or PNG file.")
        if attachment.size > MAX_BILL_SIZE_BYTES:
            raise forms.ValidationError("File size must not exceed 5 MB.")
        return attachment

    def clean(self):
        cleaned_data = super().clean()
        project = cleaned_data.get("project")
        spent_on = cleaned_data.get("expenditure_date")

        if spent_on and spent_on > timezone.localdate():
            self.add_error("expenditure_date", "Expenditure date cannot be in the future.")
        if project and spent_on and spent_on < project.start_date:
            self.add_error(
                "expenditure_date",
                f"Expenditure cannot be before the project start date ({project.start_date:%d %b %Y}).",
            )
        return cleaned_data


class ExpenditureFilterForm(BootstrapFormMixin, forms.Form):
    q = forms.CharField(required=False, label="Search",
                        widget=forms.TextInput(attrs={"placeholder": "Vendor or bill number"}))
    project = forms.ModelChoiceField(queryset=Project.objects.order_by("name"),
                                     required=False, empty_label="All projects")
    category = forms.ChoiceField(required=False,
                                 choices=[("", "All categories")] + Expenditure.CATEGORY_CHOICES)
