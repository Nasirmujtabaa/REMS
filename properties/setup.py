"""Idempotent creation of the default property categories (Residential and Commercial types)."""
import logging

logger = logging.getLogger(__name__)

# name, icon, segment, has_rooms (bedrooms relevant?), description
CATEGORY_DEFS = [
    ("Apartments", "bi-building", "residential", True, "Flats and studios in managed communities"),
    ("Villas", "bi-house-heart", "residential", True, "Standalone villas with private gardens"),
    ("Independent Houses", "bi-house-door", "residential", True, "Duplexes and independent homes"),
    ("Plots", "bi-signpost-split", "residential", False, "Residential land and plots"),
    ("Luxury Properties", "bi-gem", "residential", True, "Penthouses and premium estates"),
    ("Commercial Spaces", "bi-shop", "commercial", False, "General commercial property"),
    ("Office Space", "bi-briefcase", "commercial", False, "Offices and co-working floors"),
    ("Shops & Showrooms", "bi-bag", "commercial", False, "Retail shops, showrooms and malls"),
    ("Warehouses", "bi-box-seam", "commercial", False, "Warehouses, godowns and industrial sheds"),
]


def ensure_categories():
    """Create missing default categories and repair legacy rows created before segments existed."""
    from .models import PropertyCategory

    created_names = []
    for name, icon, segment, has_rooms, desc in CATEGORY_DEFS:
        cat, created = PropertyCategory.objects.get_or_create(
            name=name, defaults={"icon": icon, "segment": segment, "has_rooms": has_rooms, "description": desc}
        )
        if created:
            created_names.append(name)
            continue
        changed = False
        if segment == "commercial" and cat.segment != "commercial":  # legacy 'Commercial Spaces' row
            cat.segment, cat.has_rooms, changed = "commercial", False, True
        if name == "Plots" and cat.has_rooms:
            cat.has_rooms, changed = False, True
        if changed:
            cat.save()
    return created_names


def ensure_marketplace_data(sender=None, **kwargs):
    """post_migrate hook: keeps categories correct after `python manage.py migrate`."""
    try:
        ensure_categories()
    except Exception as exc:  # e.g. tables not ready during a partial migrate
        logger.warning("Could not ensure default categories: %s", exc)
