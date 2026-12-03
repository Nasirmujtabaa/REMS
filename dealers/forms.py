from django import forms
from django.contrib.auth import password_validation
from django.utils.text import slugify

from accounts.models import User, phone_validator
from core.forms import BootstrapMixin


class DealerRegisterForm(BootstrapMixin, forms.Form):
    """Public dealer sign-up. The role is ALWAYS 'owner' (Dealer) - there is no way to ask for admin rights."""

    full_name = forms.CharField(max_length=150)
    email = forms.EmailField()
    phone = forms.CharField(max_length=16, validators=[phone_validator], help_text="With country code, e.g. +919812345678")
    password1 = forms.CharField(label="Password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Confirm password", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    business_name = forms.CharField(label="Business / agency name", max_length=120, required=False)
    office_address = forms.CharField(max_length=300, required=False, widget=forms.TextInput(attrs={"placeholder": "Optional"}))

    def clean_full_name(self):
        name = " ".join(self.cleaned_data["full_name"].split())
        if len(name) < 2:
            raise forms.ValidationError("Please enter your full name.")
        return name

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this e-mail already exists. Try logging in.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords do not match.")
        elif p1:
            first, _, last = (cleaned.get("full_name") or "").partition(" ")
            probe = User(username=(cleaned.get("email") or "").split("@")[0], email=cleaned.get("email") or "", first_name=first, last_name=last)
            try:
                password_validation.validate_password(p1, probe)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return cleaned

    def _unique_username(self, email):
        base = slugify(email.split("@")[0]).replace("-", "_")[:30] or "dealer"
        username, n = base, 1
        while User.objects.filter(username__iexact=username).exists():
            n += 1
            username = f"{base}{n}"
        return username

    def save(self):
        data = self.cleaned_data
        first, _, last = data["full_name"].partition(" ")
        user = User.objects.create_user(
            username=self._unique_username(data["email"]), email=data["email"], password=data["password1"],
            first_name=first, last_name=last, role=User.Role.OWNER,
        )
        profile = user.profile  # created by the post_save signal
        profile.phone = data["phone"]
        profile.company_name = data.get("business_name", "")
        profile.office_address = data.get("office_address", "")
        profile.save()
        return user
