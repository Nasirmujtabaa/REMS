from django import forms
from django.conf import settings

from core.forms import BootstrapMixin

from .models import Amenity, Property, PropertyCategory
from .validators import validate_image_file


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    """File field accepting several images at once (Django 5 pattern)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        parent = super().clean
        if isinstance(data, (list, tuple)):
            return [parent(d, initial) for d in data if d]
        return [parent(data, initial)] if data else []


class CategorySelect(forms.Select):
    """<select> whose options carry data-segment / data-rooms / data-land so JavaScript can show the right fields."""

    def __init__(self, *args, meta=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.meta = meta or {}

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        info = self.meta.get(str(getattr(value, "value", value)))
        if info:
            option["attrs"].update({"data-segment": info["segment"], "data-rooms": "1" if info["rooms"] else "0", "data-land": "1" if info["land"] else "0"})
        return option


class PropertyForm(BootstrapMixin, forms.ModelForm):
    """Dealer / admin form to add or edit a property (including photos)."""

    segment = forms.ChoiceField(label="Property category", choices=PropertyCategory.Segment.choices, initial="residential")
    main_image = forms.FileField(required=False, label="Main image", help_text="Shown on cards and as the first gallery photo. JPG/PNG/WEBP, max 5 MB.",
                                 widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
    images = MultipleImageField(required=False, label="Additional photos", help_text="Select several files at once. Max 10 photos in total.")

    class Meta:
        model = Property
        fields = [
            "title", "description", "category", "listing_type", "price", "city", "locality", "location", "address", "state",
            "postal_code", "bedrooms", "bathrooms", "balconies", "area_value", "area_unit", "furnishing", "has_parking",
            "amenities", "availability",
        ]
        labels = {"category": "Property type", "listing_type": "Listing purpose", "price": "Price (₹)", "location": "Area / neighbourhood"}
        widgets = {
            "description": forms.Textarea(attrs={"rows": 6}),
            "amenities": forms.CheckboxSelectMultiple,
            "address": forms.TextInput(attrs={"placeholder": "Street / building (optional)"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        meta = {
            str(c.pk): {"segment": c.segment, "rooms": c.has_rooms, "land": c.slug == "plots"}
            for c in PropertyCategory.objects.all()
        }
        cat_field = self.fields["category"]
        cat_field.widget = CategorySelect(meta=meta, attrs={"class": "form-select"})
        cat_field.widget.choices = cat_field.choices
        for name in ("bedrooms", "bathrooms", "balconies"):
            self.fields[name].required = False
        self.fields["area_value"].required = True
        self.fields["area_value"].label = "Area"
        self.fields["availability"].label = "Availability status"
        self.fields["has_parking"].label = "Parking available"
        self.fields["furnishing"].label = "Furnishing status"
        if self.instance.pk:
            self.fields["segment"].initial = self.instance.category.segment
            if self.instance.area_value is None:  # legacy rows only have the sq-ft number
                self.initial["area_value"] = self.instance.area_sqft
                self.initial["area_unit"] = "sqft"

    # ---- single-field validation
    def clean_price(self):
        price = self.cleaned_data["price"]
        if price is None or price <= 0:
            raise forms.ValidationError("Price must be greater than zero.")
        return price

    def clean_area_value(self):
        value = self.cleaned_data["area_value"]
        if value is None or value <= 0:
            raise forms.ValidationError("Area must be greater than zero.")
        return value

    def clean_postal_code(self):
        code = self.cleaned_data["postal_code"].strip()
        if not code.isdigit() or len(code) != 6:
            raise forms.ValidationError("Enter a valid 6-digit PIN code.")
        return code

    def clean_bedrooms(self):
        return self.cleaned_data.get("bedrooms") or 0

    def clean_bathrooms(self):
        return self.cleaned_data.get("bathrooms") or 0

    def clean_balconies(self):
        return self.cleaned_data.get("balconies") or 0

    def clean_main_image(self):
        f = self.cleaned_data.get("main_image")
        if f and hasattr(f, "size"):
            validate_image_file(f)
        return f

    def clean_images(self):
        files = self.cleaned_data.get("images") or []
        for f in files:
            validate_image_file(f)
        return files

    # ---- cross-field validation (conditional fields)
    def clean(self):
        cleaned = super().clean()
        category, segment = cleaned.get("category"), cleaned.get("segment")
        if category and segment and category.segment != segment:
            self.add_error("category", f"'{category.name}' is not a {segment} property type. Choose a matching type.")
        if category and category.segment == "residential" and category.has_rooms and not cleaned.get("bedrooms"):
            self.add_error("bedrooms", "Number of bedrooms is required for this property type.")
        if category and not category.has_rooms:  # plots, offices, shops, warehouses: bedrooms are meaningless
            cleaned["bedrooms"] = 0
            cleaned["balconies"] = 0
        existing = self.instance.images.count() if self.instance.pk else 0
        new = (1 if cleaned.get("main_image") else 0) + len(cleaned.get("images") or [])
        if existing + new > settings.MAX_IMAGES_PER_PROPERTY:
            self.add_error("images", f"A property can have at most {settings.MAX_IMAGES_PER_PROPERTY} photos in total.")
        return cleaned


class PropertySearchForm(BootstrapMixin, forms.Form):
    """GET form used by the listing page (all fields optional)."""

    SORT_CHOICES = [
        ("newest", "Newest listings"),
        ("price_asc", "Price: Low to High"),
        ("price_desc", "Price: High to Low"),
        ("popular", "Most popular"),
    ]
    q = forms.CharField(required=False)
    segment = forms.ChoiceField(required=False, choices=[("", "Residential & Commercial")] + list(PropertyCategory.Segment.choices))
    listing_type = forms.ChoiceField(required=False, choices=[("", "Buy / Rent")] + list(Property.ListingType.choices))
    category = forms.ModelChoiceField(required=False, queryset=PropertyCategory.objects.all(), to_field_name="slug", empty_label="All types")
    min_price = forms.IntegerField(required=False, min_value=0)
    max_price = forms.IntegerField(required=False, min_value=0)
    bedrooms = forms.IntegerField(required=False, min_value=0, max_value=10)
    min_area = forms.IntegerField(required=False, min_value=0)
    max_area = forms.IntegerField(required=False, min_value=0)
    furnishing = forms.ChoiceField(required=False, choices=[("", "Any")] + list(Property.Furnishing.choices))
    amenities = forms.ModelMultipleChoiceField(required=False, queryset=Amenity.objects.all(), to_field_name="pk", widget=forms.CheckboxSelectMultiple)
    parking = forms.BooleanField(required=False)
    availability = forms.ChoiceField(required=False, choices=[("", "Available only")] + list(Property.Availability.choices))
    sort = forms.ChoiceField(required=False, choices=SORT_CHOICES)
