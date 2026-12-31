from datetime import date
from io import BytesIO

from django import forms
from django.core.files.base import ContentFile
from PIL import Image

from .models import PartnerPreference, Profile


def step_form(fields, **widgets):
    return forms.modelform_factory(Profile, fields=fields, widgets=widgets)


class PersonalForm(step_form(["display_name", "date_of_birth", "height_cm", "marital_status", "city", "state", "about"],
                             date_of_birth=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))):
    def clean_date_of_birth(self):
        dob = self.cleaned_data["date_of_birth"]
        if dob:
            t = date.today()
            age = t.year - dob.year - ((t.month, t.day) < (dob.month, dob.day))
            minimum = 18 if self.instance.user.kind == "bride" else 21
            if not minimum <= age <= 80:
                raise forms.ValidationError(f"Age must be at least {minimum} to register.")
        return dob


CareerForm = step_form(["education", "profession", "income_lpa"])
FamilyForm = step_form(["family_type", "father_occupation", "mother_occupation", "siblings", "wali_name", "wali_phone"])
FaithForm = step_form(["sect", "mother_tongue", "namaz", "quran", "modesty", "mahr_view"])
PrivacyForm = step_form(["visible_in_search", "photo_visibility", "allow_contact_requests"])
PreferenceForm = forms.modelform_factory(PartnerPreference, exclude=["profile"])


class PhotoForm(forms.Form):
    image = forms.ImageField(label="Add a photo (JPG or PNG, up to 5 MB)")

    def clean_image(self):
        upload = self.cleaned_data["image"]
        if upload.size > 5 * 1024 * 1024:
            raise forms.ValidationError("That photo is larger than 5 MB.")
        # Re-encode: drops GPS/EXIF data and anything hidden in the file.
        upload.seek(0)
        img = Image.open(upload).convert("RGB")
        img.thumbnail((1000, 1300))
        out = BytesIO()
        img.save(out, "JPEG", quality=85)
        return ContentFile(out.getvalue(), name="photo.jpg")


class SearchForm(forms.Form):
    q = forms.CharField(required=False, label="Profession or Profile ID")
    city = forms.CharField(required=False)
    age_min = forms.IntegerField(required=False, min_value=18, max_value=80, label="Age from")
    age_max = forms.IntegerField(required=False, min_value=18, max_value=80, label="Age to")
    education = forms.ChoiceField(required=False, choices=[("", "Any")] + list(Profile._meta.get_field("education").choices))
    marital_status = forms.ChoiceField(required=False, choices=[("", "Any")] + list(Profile._meta.get_field("marital_status").choices))
    sect = forms.ChoiceField(required=False, label="Community", choices=[("", "Any")] + list(Profile._meta.get_field("sect").choices))
    namaz = forms.ChoiceField(required=False, label="Salah", choices=[("", "Any")] + list(Profile._meta.get_field("namaz").choices))
    income_min = forms.IntegerField(required=False, min_value=0, label="Income from (lakh)")
