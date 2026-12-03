import csv

from django.contrib import messages
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required, role_required
from accounts.models import User
from bookings.models import Booking
from core.models import ActivityLog
from core.utils import log_activity, redirect_next
from inquiries.models import Inquiry
from properties.models import Favorite, Property, PropertyCategory, PropertyReport, RecentlyViewed
from properties.views import get_fav_ids

from .forms import CategoryForm
from .utils import apply_sort, monthly_series, paginate


@role_required("admin", "owner", "customer")
def home(request):
    """Send each role to its own dashboard."""
    return redirect({"admin": "dashboard:admin", "owner": "dealers:dashboard"}.get(request.user.role, "dashboard:customer"))


# ------------------------------------------------------------------ ADMIN
@admin_required
def admin_home(request):
    stats = [
        ("Total users", User.objects.count(), "bi-people"),
        ("Total properties", Property.objects.count(), "bi-buildings"),
        ("Active listings", Property.objects.available().count(), "bi-check2-circle"),
        ("Pending approvals", Property.objects.filter(approval_status="pending").count(), "bi-hourglass-split"),
        ("Total bookings", Booking.objects.count(), "bi-calendar-check"),
        ("Total inquiries", Inquiry.objects.count(), "bi-chat-left-text"),
        ("Open reports", PropertyReport.objects.filter(status="open").count(), "bi-flag"),
    ]
    by_category = PropertyCategory.objects.annotate(c=Count("properties")).order_by("-c")
    by_city = Property.objects.values("city").annotate(c=Count("id")).order_by("-c")[:8]
    listing_labels, listing_data = monthly_series(Property.objects.all())
    booking_labels, booking_data = monthly_series(Booking.objects.all())
    user_labels, user_data = monthly_series(User.objects.all(), field="date_joined")
    charts = {
        "category": {"labels": [c.name for c in by_category], "data": [c.c for c in by_category]},
        "city": {"labels": [r["city"] for r in by_city], "data": [r["c"] for r in by_city]},
        "listings": {"labels": listing_labels, "data": listing_data},
        "bookings": {"labels": booking_labels, "data": booking_data},
        "users": {"labels": user_labels, "data": user_data},
    }
    pending = Property.objects.filter(approval_status="pending").select_related("owner", "category")[:5]
    return render(request, "dashboard/admin_home.html", {"stats": stats, "charts": charts, "pending": pending})


@admin_required
def manage_users(request):
    qs = User.objects.select_related("profile")
    q = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    if role in User.Role.values:
        qs = qs.filter(role=role)
    qs, sort, direction = apply_sort(request, qs, {"username": "username", "role": "role", "joined": "date_joined", "email": "email"}, "joined")
    page, querystring = paginate(request, qs)
    return render(request, "dashboard/users.html", {"page_obj": page, "q": q, "role": role, "sort": sort, "dir": direction, "querystring": querystring, "roles": User.Role.choices})


@require_POST
@admin_required
def user_action(request, pk):
    target = get_object_or_404(User, pk=pk)
    action = request.POST.get("action")
    if target.pk == request.user.pk:
        messages.error(request, "You cannot change or delete your own account here.")
    elif action == "toggle":
        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
        log_activity(request, "user_toggled", f"{target.username} active={target.is_active}")
        messages.success(request, f"{target.username} is now {'active' if target.is_active else 'deactivated'}.")
    elif action == "delete":
        log_activity(request, "user_deleted", target.username)
        target.delete()
        messages.success(request, "User deleted.")
    elif action in User.Role.values:
        target.role = action
        target.save(update_fields=["role"])
        log_activity(request, "role_changed", f"{target.username} -> {action}")
        messages.success(request, f"{target.username} is now {target.get_role_display()}.")
    return redirect_next(request, "dashboard:users")


@admin_required
def manage_properties(request):
    qs = Property.objects.select_related("owner", "category").prefetch_related("images")
    q = request.GET.get("q", "").strip()
    approval = request.GET.get("approval", "")
    availability = request.GET.get("availability", "")
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(city__icontains=q) | Q(property_code__icontains=q) | Q(owner__username__icontains=q))
    if approval in Property.Approval.values:
        qs = qs.filter(approval_status=approval)
    if availability in Property.Availability.values:
        qs = qs.filter(availability=availability)
    qs, sort, direction = apply_sort(request, qs, {"title": "title", "price": "price", "city": "city", "created": "created_at", "views": "views_count"}, "created")
    page, querystring = paginate(request, qs)
    ctx = {"page_obj": page, "q": q, "approval": approval, "availability": availability, "sort": sort, "dir": direction, "querystring": querystring,
           "approvals": Property.Approval.choices, "availabilities": Property.Availability.choices}
    return render(request, "dashboard/properties.html", ctx)


@admin_required
def manage_categories(request):
    edit_id = request.GET.get("edit")
    instance = get_object_or_404(PropertyCategory, pk=edit_id) if edit_id and edit_id.isdigit() else None
    form = CategoryForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        cat = form.save()
        log_activity(request, "category_saved", cat.name)
        messages.success(request, "Category saved.")
        return redirect("dashboard:categories")
    cats = PropertyCategory.objects.annotate(total=Count("properties"))
    return render(request, "dashboard/categories.html", {"categories": cats, "form": form, "editing": instance})


@require_POST
@admin_required
def delete_category(request, pk):
    cat = get_object_or_404(PropertyCategory, pk=pk)
    if cat.properties.exists():
        messages.error(request, "This category still has properties. Move or delete them first.")
    else:
        log_activity(request, "category_deleted", cat.name)
        cat.delete()
        messages.success(request, "Category deleted.")
    return redirect("dashboard:categories")


@admin_required
def activity_logs(request):
    qs = ActivityLog.objects.select_related("user")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(action__icontains=q) | Q(detail__icontains=q) | Q(user__username__icontains=q))
    page, querystring = paginate(request, qs, 15)
    return render(request, "dashboard/logs.html", {"page_obj": page, "q": q, "querystring": querystring})


def _safe(value):
    """Neutralise spreadsheet formula injection in CSV exports."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


@admin_required
def export_csv(request, kind):
    exporters = {
        "users": (["id", "username", "email", "role", "active", "joined"],
                  lambda: [[u.id, u.username, u.email, u.role, u.is_active, u.date_joined.date()] for u in User.objects.all()]),
        "properties": (["code", "title", "category", "type", "price_inr", "city", "approval", "availability", "owner", "created"],
                       lambda: [[p.property_code, p.title, p.category.name, p.listing_type, p.price, p.city, p.approval_status, p.availability, p.owner.username, p.created_at.date()]
                                for p in Property.objects.select_related("category", "owner")]),
        "bookings": (["id", "property", "customer", "date", "slot", "status"],
                     lambda: [[b.id, b.property.property_code, b.customer.username, b.date, b.time_slot, b.status] for b in Booking.objects.select_related("property", "customer")]),
        "inquiries": (["id", "property", "customer", "type", "status", "created"],
                      lambda: [[i.id, i.property.property_code, i.customer.username, i.kind, i.status, i.created_at.date()] for i in Inquiry.objects.select_related("property", "customer")]),
    }
    if kind not in exporters:
        messages.error(request, "Unknown report.")
        return redirect("dashboard:admin")
    header, rows = exporters[kind]
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="estateflow_{kind}_{timezone.localdate()}.csv"'
    writer = csv.writer(response)
    writer.writerow(header)
    for row in rows():
        writer.writerow([_safe(v) for v in row])
    log_activity(request, "export_csv", kind)
    return response


# ------------------------------------------------------------------ DEALER (role "owner")
@role_required("owner")
def owner_home(request):
    """Dealer dashboard - every number is a live database count for THIS dealer only."""
    mine = Property.objects.filter(owner=request.user)
    today = timezone.localdate()
    enquiries = Inquiry.objects.filter(property__owner=request.user)
    visits = Booking.objects.filter(property__owner=request.user)
    upcoming = visits.filter(date__gte=today, status__in=Booking.ACTIVE_STATUSES).select_related("property", "customer").order_by("date", "time_slot")
    stats = [
        ("Total properties", mine.count(), "bi-buildings"),
        ("Active listings", mine.available().count(), "bi-check2-circle"),
        ("Pending approval", mine.filter(approval_status="pending").count(), "bi-hourglass-split"),
        ("Sold", mine.filter(availability="sold").count(), "bi-bag-check"),
        ("Rented", mine.filter(availability="rented").count(), "bi-key"),
        ("Buyer enquiries", enquiries.count(), "bi-chat-left-text"),
        ("Pending viewing requests", visits.filter(status="pending").count(), "bi-calendar-event"),
    ]
    performance = mine.annotate(
        favs=Count("favorited_by", distinct=True), inq=Count("inquiries", distinct=True), visit_count=Count("bookings", distinct=True)
    ).order_by("-views_count")[:8]
    labels, data = monthly_series(enquiries)
    charts = {
        "views": {"labels": [p.title[:22] for p in performance], "views": [p.views_count for p in performance], "favs": [p.favs for p in performance], "inq": [p.inq for p in performance]},
        "status": {"labels": ["Published", "Pending", "Draft", "Rejected"], "data": [mine.filter(approval_status=s).count() for s in ("approved", "pending", "draft", "rejected")]},
        "inquiries": {"labels": labels, "data": data},
    }
    recent_inq = enquiries.select_related("property", "customer")[:5]
    context = {"stats": stats, "performance": performance, "charts": charts, "upcoming": upcoming[:5], "recent_inquiries": recent_inq,
               "needs_attention": mine.filter(approval_status__in=["draft", "rejected"]).count()}
    return render(request, "dashboard/owner_home.html", context)


# ------------------------------------------------------------------ CUSTOMER
@role_required("customer")
def customer_home(request):
    user = request.user
    today = timezone.localdate()
    favs = Favorite.objects.filter(user=user).select_related("property", "property__category").prefetch_related("property__images")[:4]
    upcoming = Booking.objects.filter(customer=user, date__gte=today, status__in=Booking.ACTIVE_STATUSES).select_related("property").order_by("date", "time_slot")[:5]
    history = Booking.objects.filter(customer=user).select_related("property")[:6]
    inquiries = Inquiry.objects.filter(customer=user).select_related("property")[:5]
    viewed = RecentlyViewed.objects.filter(user=user).select_related("property", "property__category").prefetch_related("property__images")[:4]
    stats = [
        ("Saved properties", Favorite.objects.filter(user=user).count(), "bi-heart"),
        ("Upcoming visits", Booking.objects.filter(customer=user, date__gte=today, status__in=Booking.ACTIVE_STATUSES).count(), "bi-calendar-event"),
        ("Inquiries", Inquiry.objects.filter(customer=user).count(), "bi-chat-left-text"),
        ("Total bookings", Booking.objects.filter(customer=user).count(), "bi-calendar-check"),
    ]
    ctx = {"fav_ids": get_fav_ids(user), "favs": favs, "upcoming": upcoming, "history": history, "inquiries": inquiries, "viewed": viewed, "stats": stats}
    return render(request, "dashboard/customer_home.html", ctx)
