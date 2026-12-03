"""Turns a free-text question into database filters and returns REAL listings.

The AI model never invents listings: it only receives what this module found in PostgreSQL."""
import re

from properties.models import Property, PropertyCategory

UNIT_MULTIPLIER = {"crore": 10_000_000, "crores": 10_000_000, "cr": 10_000_000, "lakh": 100_000, "lakhs": 100_000, "lac": 100_000, "lacs": 100_000, "l": 100_000, "k": 1_000, "thousand": 1_000}
NUM = r"(\d[\d,]*(?:\.\d+)?)\s*(crores?|cr|lakhs?|lacs?|l|k|thousand)?\b"
CATEGORY_WORDS = {  # residential words -> one category slug
    "apartment": "apartments", "flat": "apartments", "villa": "villas", "house": "independent-houses", "home": "independent-houses",
    "plot": "plots", "land": "plots", "penthouse": "luxury-properties", "luxury": "luxury-properties", "studio": "apartments",
}
COMMERCIAL_WORDS = {  # commercial words -> category slugs (the generic 'commercial-spaces' type always matches too)
    "office": ("office-space", "commercial-spaces"), "shop": ("shops-showrooms", "commercial-spaces"),
    "showroom": ("shops-showrooms", "commercial-spaces"), "retail": ("shops-showrooms", "commercial-spaces"),
    "warehouse": ("warehouses", "commercial-spaces"), "godown": ("warehouses", "commercial-spaces"),
}
SEARCH_RE = re.compile(r"\b(show|find|recommend|suggest|looking|list|listings|available|properties|bhk)\b")


def _amount(num, unit):
    value = float(num.replace(",", ""))
    if unit:
        value *= UNIT_MULTIPLIER[unit.lower()]
    return int(value)


def parse_query(text, cities, localities=()):
    """Extract filters (city, locality, bhk, budget, type, residential/commercial, rent/sale, parking) from the message."""
    t = text.lower()
    f = {}
    for city in cities:
        if city.lower() in t:
            f["city"] = city
            break
    for loc in sorted(localities, key=len, reverse=True):  # longest first: "Hinjewadi Phase 1" before "Hinjewadi"
        if loc and loc.lower() in t:
            f["locality"] = loc
            break
    if re.search(r"\bresidential\b", t):
        f["segment"] = "residential"
    elif re.search(r"\bcommercial\b", t):
        f["segment"] = "commercial"
    m = re.search(r"(\d+)\s*-?\s*(?:bhk|bedroom|bed)", t)
    if m:
        f["bedrooms"] = int(m.group(1))
    if re.search(r"\b(rent|rental|lease|tenant)\b", t):
        f["listing_type"] = "rent"
    elif re.search(r"\b(buy|purchase|sale|own)\b", t):
        f["listing_type"] = "sale"
    for word, slug in CATEGORY_WORDS.items():
        if re.search(rf"\b{word}s?\b", t):
            f["category_slug"] = slug
            f.setdefault("segment", "residential")
            break
    else:
        for word, slugs in COMMERCIAL_WORDS.items():
            if re.search(rf"\b{word}s?\b", t):
                f["category_slugs"] = list(slugs)
                f["segment"] = "commercial"
                break
    if "parking" in t:
        f["parking"] = True
    between = re.search(rf"between\s+{NUM}\s+(?:and|to|-)\s+{NUM}", t)
    if between:
        n1, u1, n2, u2 = between.groups()
        u1 = u1 or u2
        f["min_price"], f["max_price"] = _amount(n1, u1), _amount(n2, u2)
    else:
        mx = re.search(rf"(?:under|below|less than|upto|up to|within|max(?:imum)?|budget(?: of)?)\s*(?:rs\.?|inr|₹)?\s*{NUM}", t)
        mn = re.search(rf"(?:above|over|more than|at least|min(?:imum)?)\s*(?:rs\.?|inr|₹)?\s*{NUM}", t)
        if mx:
            f["max_price"] = _amount(mx.group(1), mx.group(2))
        if mn:
            f["min_price"] = _amount(mn.group(1), mn.group(2))
    return f


def wants_listings(text, filters):
    """A listing search is run when concrete filters were detected or the user explicitly asks to browse."""
    return bool(filters) or bool(SEARCH_RE.search(text.lower()))


def describe_filters(f):
    parts = []
    if f.get("bedrooms"):
        parts.append(f"{f['bedrooms']}+ bedrooms")
    if f.get("category_slug"):
        parts.append(f["category_slug"].replace("-", " "))
    elif f.get("category_slugs"):
        parts.append(f["category_slugs"][0].replace("-", " "))
    elif f.get("segment"):
        parts.append(f["segment"])
    if f.get("listing_type"):
        parts.append("for " + ("rent" if f["listing_type"] == "rent" else "sale"))
    if f.get("locality"):
        parts.append("in " + f["locality"])
    if f.get("city"):
        parts.append("in " + f["city"])
    if f.get("max_price"):
        parts.append(f"max ₹{f['max_price']:,}")
    if f.get("min_price"):
        parts.append(f"min ₹{f['min_price']:,}")
    if f.get("parking"):
        parts.append("with parking")
    return ", ".join(parts) or "no specific filters"


def search_listings(filters, limit=5):
    qs = Property.objects.available().select_related("category", "owner", "owner__profile").prefetch_related("images", "amenities")
    if filters.get("city"):
        qs = qs.filter(city__iexact=filters["city"])
    if filters.get("bedrooms"):
        qs = qs.filter(bedrooms__gte=filters["bedrooms"])
    if filters.get("listing_type"):
        qs = qs.filter(listing_type=filters["listing_type"])
    if filters.get("locality"):
        qs = qs.filter(locality__iexact=filters["locality"])
    if filters.get("segment"):
        qs = qs.filter(category__segment=filters["segment"])
    if filters.get("category_slug"):
        qs = qs.filter(category__slug=filters["category_slug"])
    if filters.get("category_slugs"):
        qs = qs.filter(category__slug__in=filters["category_slugs"])
    if filters.get("parking"):
        qs = qs.filter(has_parking=True)
    if filters.get("max_price"):
        qs = qs.filter(price__lte=filters["max_price"])
    if filters.get("min_price"):
        qs = qs.filter(price__gte=filters["min_price"])
    return list(qs.order_by("-is_verified", "price")[:limit])


def listing_to_dict(p):
    return {
        "id": p.pk, "code": p.property_code, "title": p.title, "type": p.category.name, "segment": p.category.get_segment_display(),
        "listing": p.get_listing_type_display(), "price": p.display_price(), "city": p.city, "location": p.location,
        "locality": p.locality, "dealer": p.owner.profile.company_name or p.owner.display_name, "area": p.display_area(),
        "bedrooms": p.bedrooms, "bathrooms": p.bathrooms, "area_sqft": p.area_sqft, "furnishing": p.get_furnishing_display(),
        "parking": "Yes" if p.has_parking else "No", "amenities": [a.name for a in p.amenities.all()][:6],
        "availability": p.get_availability_display(), "verified": p.is_verified,
        "url": f"/properties/{p.pk}/", "image": p.cover_url(),
    }


def known_cities():
    return list(Property.objects.public().values_list("city", flat=True).distinct())


def known_localities():
    return list(Property.objects.public().exclude(locality="").values_list("locality", flat=True).distinct())
