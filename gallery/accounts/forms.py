from django import forms
from django.contrib.auth.forms import BaseUserCreationForm

from .models import Role, User


class RegistrationForm(BaseUserCreationForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")

    def clean_email(self):
        return User.objects.normalize_email(self.cleaned_data["email"])


class StaffCreationForm(RegistrationForm):
    role = forms.ChoiceField(choices=[(role.value, role.label) for role in (Role.ADMIN, Role.HEAD_ADMIN)])


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name")


class LoginForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(strip=False)


class DeletionForm(forms.Form):
    password = forms.CharField(strip=False)
