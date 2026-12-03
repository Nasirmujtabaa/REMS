from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

from core.forms import BootstrapMixin

from .models import User, UserProfile, phone_validator


class LoginForm(BootstrapMixin, AuthenticationForm):
    username = forms.CharField(label="Username or e-mail", widget=forms.TextInput(attrs={"autofocus": True}))


class RegisterForm(BootstrapMixin, UserCreationForm):
    """Public BUYER registration. The role is fixed to customer; dealers register at /dealers/register/ and
    nobody can choose admin privileges here."""
    phone = forms.CharField(max_length=16, required=False, validators=[phone_validator])

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this e-mail already exists.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.Role.CUSTOMER  # fixed: no role field exists on this form
        if commit:
            user.save()
            profile = user.profile
            profile.phone = self.cleaned_data.get("phone", "")
            profile.save()
        return user


class UserUpdateForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email")

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This e-mail is already used by another account.")
        return email


class ProfileForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ("phone", "city", "company_name", "office_address", "bio", "avatar")
        widgets = {"bio": forms.Textarea(attrs={"rows": 3})}

    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if avatar and hasattr(avatar, "size") and avatar.size > 2 * 1024 * 1024:
            raise forms.ValidationError("Avatar must be smaller than 2 MB.")
        return avatar
