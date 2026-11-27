from django import forms

from mplad_monitor.form_utils import BootstrapFormMixin


class LoginForm(BootstrapFormMixin, forms.Form):
    """A plain Django Form (not a ModelForm) because it is not saved to the database."""

    username = forms.CharField(max_length=150, widget=forms.TextInput(attrs={"autofocus": True}))
    password = forms.CharField(widget=forms.PasswordInput)
    remember_me = forms.BooleanField(required=False, initial=True, label="Keep me signed in")
