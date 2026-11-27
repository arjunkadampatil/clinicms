from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from .models import Role, User

DATE_INPUT = forms.DateInput(attrs={"type": "date"})


class LoginForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={"autofocus": True, "autocomplete": "username"}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))


class PatientSignupForm(UserCreationForm):
    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)
    email = forms.EmailField()

    class Meta:
        model = User
        fields = ["first_name", "last_name", "username", "email", "phone", "date_of_birth", "gender"]
        widgets = {"date_of_birth": DATE_INPUT}

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = Role.PATIENT
        if commit:
            user.save()
        return user


class PatientForm(forms.ModelForm):
    """Used by the front desk to register walk-in patients (no password; they can reset later)."""

    first_name = forms.CharField(max_length=150)
    last_name = forms.CharField(max_length=150)

    class Meta:
        model = User
        fields = [
            "first_name",
            "last_name",
            "email",
            "phone",
            "date_of_birth",
            "gender",
            "blood_group",
            "address",
        ]
        widgets = {"date_of_birth": DATE_INPUT}

    def save(self, commit=True):
        user = super().save(commit=False)
        if not user.pk:
            user.role = Role.PATIENT
            user.username = self._unique_username()
            user.set_unusable_password()
        if commit:
            user.save()
        return user

    def _unique_username(self):
        base = (self.cleaned_data["first_name"] + self.cleaned_data["last_name"]).lower()
        base = "".join(ch for ch in base if ch.isalnum())[:20] or "patient"
        candidate, n = base, 1
        while User.objects.filter(username=candidate).exists():
            n += 1
            candidate = f"{base}{n}"
        return candidate


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone", "date_of_birth", "gender", "blood_group", "address"]
        widgets = {"date_of_birth": DATE_INPUT}


class DoctorProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "phone", "specialization", "consultation_fee"]
