"""Shared helpers for the test-suite."""
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from accounts.models import User
from properties.models import Property, PropertyCategory, PropertyImage
from properties.setup import ensure_categories


def make_user(username, role="customer", password="Str0ng!Pass123"):
    return User.objects.create_user(username=username, email=f"{username}@test.example", password=password, role=role)


def image_file(name="x.png", size=(60, 40), color="green"):
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def make_property(owner, with_image=True, **kwargs):
    """Create a published, available property (with a cover image unless with_image=False)."""
    ensure_categories()
    cat_name = kwargs.pop("category", "Apartments")
    cat = PropertyCategory.objects.filter(name=cat_name).first() or PropertyCategory.objects.create(name=cat_name)
    data = dict(title="Test Apartment", description="A nice place.", category=cat, listing_type="sale", price=6500000,
                location="Hebbal", locality="Hebbal", city="Bengaluru", state="Karnataka", postal_code="560024", bedrooms=2, bathrooms=2,
                area_sqft=1100, area_value=1100, owner=owner, approval_status="approved")
    data.update(kwargs)
    prop = Property.objects.create(**data)
    if with_image:
        PropertyImage.objects.create(property=prop, image_url="https://example.com/p.jpg", is_cover=True)
    return prop
