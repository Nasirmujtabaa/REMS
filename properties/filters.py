from django.db.models import Q

from .models import Property

SORT_MAP = {
    "newest": "-created_at",
    "price_asc": "price",
    "price_desc": "-price",
    "popular": "-views_count",
}


def search_properties(qs, data):
    """Apply cleaned search-form data to a Property queryset. Used by the listing page and the API."""
    q = (data.get("q") or "").strip()
    if q:
        qs = qs.filter(
            Q(title__icontains=q) | Q(location__icontains=q) | Q(locality__icontains=q) | Q(address__icontains=q)
            | Q(city__icontains=q) | Q(state__icontains=q) | Q(postal_code__icontains=q) | Q(property_code__icontains=q)
        )
    if data.get("segment"):
        qs = qs.filter(category__segment=data["segment"])
    if data.get("listing_type"):
        qs = qs.filter(listing_type=data["listing_type"])
    if data.get("category"):
        qs = qs.filter(category=data["category"])
    if data.get("min_price") is not None:
        qs = qs.filter(price__gte=data["min_price"])
    if data.get("max_price") is not None:
        qs = qs.filter(price__lte=data["max_price"])
    if data.get("bedrooms") is not None:
        qs = qs.filter(bedrooms__gte=data["bedrooms"])
    if data.get("min_area") is not None:
        qs = qs.filter(area_sqft__gte=data["min_area"])
    if data.get("max_area") is not None:
        qs = qs.filter(area_sqft__lte=data["max_area"])
    if data.get("furnishing"):
        qs = qs.filter(furnishing=data["furnishing"])
    if data.get("parking"):
        qs = qs.filter(has_parking=True)
    if data.get("availability"):
        qs = qs.filter(availability=data["availability"])
    for amenity in data.get("amenities") or []:
        qs = qs.filter(amenities=amenity)  # property must have ALL selected amenities
    return qs.order_by(SORT_MAP.get(data.get("sort") or "newest", "-created_at"), "-id")
