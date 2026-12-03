from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import redirect, render

from accounts.models import User
from properties.models import Property, PropertyCategory
from properties.views import get_fav_ids

from .forms import ContactForm


def home(request):
    public = Property.objects.public().select_related("category", "owner").prefetch_related("images")
    featured = list(public.filter(is_featured=True, availability="available")[:6])
    if len(featured) < 6:
        extra = public.exclude(pk__in=[p.pk for p in featured]).filter(availability="available")[: 6 - len(featured)]
        featured += list(extra)
    recent = list(public.order_by("-created_at")[:4])
    categories = PropertyCategory.objects.annotate(
        total=Count("properties", filter=Q(properties__approval_status="approved", properties__availability="available"))
    ).order_by("segment", "name")
    cities = (
        Property.objects.available()
        .values("city")
        .annotate(total=Count("id"))
        .order_by("-total", "city")[:6]
    )
    locations = []
    for row in cities:
        sample = public.filter(city=row["city"], availability="available").first()
        locations.append({"city": row["city"], "total": row["total"], "image": sample.cover_url() if sample else ""})
    context = {
        "featured": featured,
        "recent": recent,
        "categories": categories,
        "residential_types": [c for c in categories if c.segment == "residential"],
        "commercial_types": [c for c in categories if c.segment == "commercial"],
        "locations": locations,
        "stats": {
            "properties": Property.objects.available().count(),
            "cities": Property.objects.available().values("city").distinct().count(),
            "owners": User.objects.filter(role="owner", is_active=True).count(),
        },
        "fav_ids": get_fav_ids(request.user),
    }
    return render(request, "core/home.html", context)


def about(request):
    return render(request, "core/about.html")


def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Thank you! Your message has been sent. We'll get back to you soon.")
        return redirect("core:contact")
    return render(request, "core/contact.html", {"form": form})


def privacy(request):
    return render(request, "core/privacy.html")


def terms(request):
    return render(request, "core/terms.html")


def error_403(request, exception=None):
    return render(request, "403.html", status=403)


def error_404(request, exception=None):
    return render(request, "404.html", status=404)


def error_500(request):
    return render(request, "500.html", status=500)
