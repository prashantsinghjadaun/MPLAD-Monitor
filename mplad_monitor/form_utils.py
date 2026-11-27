"""
Small helper shared by all our forms.

Bootstrap needs CSS classes such as "form-control" on every input.
Instead of repeating this in every form, each form inherits this mixin.
"""

from django import forms


class BootstrapFormMixin:
    """Adds the correct Bootstrap 5 CSS class to every field widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                css_class = "form-check-input"
            elif isinstance(widget, forms.Select):
                css_class = "form-select"
            else:
                css_class = "form-control"
            existing = widget.attrs.get("class", "")
            widget.attrs["class"] = (existing + " " + css_class).strip()

    def full_clean(self):
        """After validation, mark fields with errors so Bootstrap shows them in red."""
        super().full_clean()
        for field_name in self.errors:
            if field_name in self.fields:
                widget = self.fields[field_name].widget
                widget.attrs["class"] = widget.attrs.get("class", "") + " is-invalid"
