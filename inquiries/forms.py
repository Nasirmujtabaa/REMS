from django import forms

from accounts.models import phone_validator
from core.forms import BootstrapMixin

from .models import Inquiry


class InquiryForm(BootstrapMixin, forms.ModelForm):
    phone = forms.CharField(max_length=16, required=False, validators=[phone_validator])

    class Meta:
        model = Inquiry
        fields = ["kind", "phone", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 5})}

    def clean_message(self):
        msg = self.cleaned_data["message"].strip()
        if len(msg) < 10:
            raise forms.ValidationError("Please write at least 10 characters so the owner can help you.")
        return msg


class RespondForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Inquiry
        fields = ["status", "response"]
        widgets = {"response": forms.Textarea(attrs={"rows": 3})}
