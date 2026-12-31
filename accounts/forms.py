from django import forms
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone

from .models import User


class RegisterForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput)
    kind = forms.ChoiceField(choices=User.Kind.choices, widget=forms.RadioSelect, label="I am registering as a")
    terms = forms.BooleanField(label="I accept the Terms & Conditions and Privacy Policy")

    class Meta:
        model = User
        fields = ["full_name", "email", "mobile", "kind"]
        labels = {"mobile": "Mobile number"}

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try logging in.")
        return email

    def clean(self):
        data = super().clean()
        if data.get("password"):
            try:
                validate_password(data["password"], User(email=data.get("email", ""), full_name=data.get("full_name", "")))
            except forms.ValidationError as e:
                self.add_error("password", e)
        return data

    def save(self):
        d = self.cleaned_data
        return User.objects.create_user(d["email"], d["mobile"], d["password"], full_name=d["full_name"],
                                        kind=d["kind"], terms_accepted_at=timezone.now())


def settings_form(*fields):
    return forms.modelform_factory(User, fields=fields)


PreferencesForm = settings_form("language", "theme")
NotificationsForm = settings_form("notify_match", "notify_interest", "notify_contact", "notify_subscription", "notify_email", "notify_sms")
