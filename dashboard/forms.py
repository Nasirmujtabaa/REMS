from core.forms import BootstrapMixin
from properties.models import PropertyCategory
from django import forms


class CategoryForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = PropertyCategory
        fields = ["name", "icon", "description"]
