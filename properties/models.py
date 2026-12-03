from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.templatetags.static import static
from django.utils import timezone
from django.utils.text import slugify

from .utils import format_inr
from .validators import validate_image_file


class PropertyCategory(models.Model):
    """A property TYPE (Apartment, Villa, Office...). `segment` says whether the type is Residential or Commercial."""

    class Segment(models.TextChoices):
        RESIDENTIAL = "residential", "Residential"
        COMMERCIAL = "commercial", "Commercial"

    name = models.CharField(max_length=60, unique=True)
    segment = models.CharField(max_length=12, choices=Segment.choices, default=Segment.RESIDENTIAL, db_index=True)
    has_rooms = models.BooleanField(default=True, help_text="Bedrooms/bathrooms are relevant for this type (not for plots, offices...)")
    slug = models.SlugField(max_length=70, unique=True, blank=True)
    icon = models.CharField(max_length=40, default="bi-house-door", help_text="Bootstrap Icons class")
    description = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name_plural = "property categories"
        ordering = ["name"]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Amenity(models.Model):
    name = models.CharField(max_length=60, unique=True)
    icon = models.CharField(max_length=40, default="bi-check2-circle")

    class Meta:
        verbose_name_plural = "amenities"
        ordering = ["name"]

    def __str__(self):
        return self.name


class PropertyQuerySet(models.QuerySet):
    def public(self):
        """Approved listings visible to everybody."""
        return self.filter(approval_status=Property.Approval.APPROVED)

    def available(self):
        return self.public().filter(availability=Property.Availability.AVAILABLE)


AREA_FACTORS = {"sqft": 1.0, "sqm": 10.7639, "sqyd": 9.0, "cent": 435.6, "guntha": 1089.0, "acre": 43560.0}


class Property(models.Model):
    class AreaUnit(models.TextChoices):
        SQFT = "sqft", "sq ft"
        SQM = "sqm", "sq m"
        SQYD = "sqyd", "sq yd"
        CENT = "cent", "cent"
        GUNTHA = "guntha", "guntha"
        ACRE = "acre", "acre"

    class ListingType(models.TextChoices):
        SALE = "sale", "Buy"
        RENT = "rent", "Rent"

    class Furnishing(models.TextChoices):
        UNFURNISHED = "unfurnished", "Unfurnished"
        SEMI = "semi", "Semi-furnished"
        FULL = "furnished", "Fully furnished"

    class Approval(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Published"
        REJECTED = "rejected", "Rejected"

    class Availability(models.TextChoices):
        AVAILABLE = "available", "Available"
        SOLD = "sold", "Sold"
        RENTED = "rented", "Rented"

    property_code = models.CharField(max_length=12, unique=True, blank=True, editable=False)
    title = models.CharField(max_length=150)
    description = models.TextField()
    category = models.ForeignKey(PropertyCategory, on_delete=models.PROTECT, related_name="properties")
    listing_type = models.CharField(max_length=4, choices=ListingType.choices, default=ListingType.SALE)
    price = models.PositiveBigIntegerField(help_text="Total price (sale) or monthly rent (rent) in INR")
    location = models.CharField("location / area", max_length=200)
    city = models.CharField(max_length=80, db_index=True)
    locality = models.CharField(max_length=120, blank=True)
    address = models.CharField("street address", max_length=255, blank=True)
    state = models.CharField(max_length=80)
    postal_code = models.CharField(max_length=10)
    bedrooms = models.PositiveSmallIntegerField(default=0)
    bathrooms = models.PositiveSmallIntegerField(default=0)
    balconies = models.PositiveSmallIntegerField(default=0)
    area_sqft = models.PositiveIntegerField("area in sq ft (calculated)")
    area_value = models.DecimalField("area", max_digits=12, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("0.01"))])
    area_unit = models.CharField(max_length=6, choices=AreaUnit.choices, default=AreaUnit.SQFT)
    furnishing = models.CharField(max_length=12, choices=Furnishing.choices, default=Furnishing.UNFURNISHED)
    has_parking = models.BooleanField("parking available", default=False)
    amenities = models.ManyToManyField(Amenity, blank=True, related_name="properties")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="properties")
    approval_status = models.CharField(max_length=10, choices=Approval.choices, default=Approval.PENDING)
    availability = models.CharField(max_length=10, choices=Availability.choices, default=Availability.AVAILABLE)
    is_verified = models.BooleanField(default=False, help_text="Shown as the 'Verified' badge")
    is_featured = models.BooleanField(default=False)
    views_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = PropertyQuerySet.as_manager()

    class Meta:
        verbose_name_plural = "properties"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["listing_type", "price"]),
            models.Index(fields=["approval_status", "availability"]),
            models.Index(fields=["city", "locality"]),
            models.Index(fields=["owner", "approval_status"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(price__gt=0), name="property_price_positive"),
            models.CheckConstraint(condition=Q(area_sqft__gt=0), name="property_area_positive"),
        ]

    def save(self, *args, **kwargs):
        if self.area_value:  # keep the searchable sq-ft value in sync with what the dealer typed
            self.area_sqft = max(1, int(round(float(self.area_value) * AREA_FACTORS.get(self.area_unit, 1.0))))
        super().save(*args, **kwargs)
        if not self.property_code:  # needs the primary key, so set it after the first save
            self.property_code = f"EF-{self.pk:05d}"
            super().save(update_fields=["property_code"])

    def __str__(self):
        return f"{self.title} ({self.property_code})"

    # ---- display helpers (also used by templates and the chatbot)
    def display_price(self):
        return format_inr(self.price, self.listing_type)

    def cover_url(self):
        images = list(self.images.all())  # uses prefetch cache when available
        if not images:
            return static("img/placeholder.svg")
        cover = next((i for i in images if i.is_cover), images[0])
        return cover.url()

    def gallery(self):
        return list(self.images.all())

    def is_available(self):
        return self.availability == self.Availability.AVAILABLE

    def segment(self):
        return self.category.segment

    def display_area(self):
        if self.area_value:
            return f"{format(Decimal(str(self.area_value)).normalize(), 'f')} {self.get_area_unit_display()}"
        return f"{self.area_sqft:,} sq ft"

    def price_per_sqft(self):
        if self.listing_type == self.ListingType.SALE and self.area_sqft:
            return int(self.price / self.area_sqft)
        return None

    def status_key(self):
        """One word used for badges: draft / pending / rejected / published / sold / rented."""
        if self.approval_status != self.Approval.APPROVED:
            return self.approval_status
        return "published" if self.availability == self.Availability.AVAILABLE else self.availability

    def status_label(self):
        if self.approval_status != self.Approval.APPROVED:
            return self.get_approval_status_display()
        return "Published" if self.availability == self.Availability.AVAILABLE else self.get_availability_display()

    def is_new(self):
        return self.created_at >= timezone.now() - timedelta(days=7)

    def has_images(self):
        return len(self.images.all()) > 0

    def bhk_label(self):
        return f"{self.bedrooms} BHK" if self.bedrooms else self.category.name


class PropertyImage(models.Model):
    """An image is either an uploaded file or an external URL (used by the demo seed data)."""

    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="properties/%Y/%m/", blank=True, validators=[validate_image_file])
    image_url = models.URLField(max_length=500, blank=True)
    caption = models.CharField(max_length=120, blank=True)
    is_cover = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-is_cover", "order", "id"]

    def url(self):
        if self.image:
            return self.image.url
        return self.image_url or static("img/placeholder.svg")

    def __str__(self):
        return f"Image {self.pk} of {self.property_id}"


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites")
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="favorited_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "property"], name="unique_favorite")]

    def __str__(self):
        return f"{self.user_id} ♥ {self.property_id}"


class RecentlyViewed(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recently_viewed")
    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="viewed_by")
    viewed_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-viewed_at"]
        constraints = [models.UniqueConstraint(fields=["user", "property"], name="unique_recently_viewed")]


class PropertyReport(models.Model):
    """A buyer reports a listing (inaccurate, fraud, duplicate...). Reviewed by admins."""

    class Reason(models.TextChoices):
        INACCURATE = "inaccurate", "Incorrect information"
        FRAUD = "fraud", "Suspected fraud / scam"
        DUPLICATE = "duplicate", "Duplicate listing"
        INAPPROPRIATE = "inappropriate", "Inappropriate content"
        UNAVAILABLE = "unavailable", "Property no longer available"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        REVIEWED = "reviewed", "Action taken"
        DISMISSED = "dismissed", "Dismissed"

    property = models.ForeignKey(Property, on_delete=models.CASCADE, related_name="reports")
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="property_reports")
    reason = models.CharField(max_length=15, choices=Reason.choices)
    details = models.TextField(max_length=1000, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    admin_note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["property", "reporter"], condition=Q(status="open"), name="one_open_report_per_user"),
        ]

    def __str__(self):
        return f"Report #{self.pk} on {self.property_id} ({self.reason})"
