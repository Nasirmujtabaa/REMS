import datetime

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import role_required
from core.utils import log_activity, redirect_next
from notifications.utils import notify
from properties.models import Property

from .forms import BookingForm
from .models import TIME_SLOTS, Booking

# who may move a booking from one status to another
OWNER_TRANSITIONS = {
    "pending": ["confirmed", "rejected"],
    "confirmed": ["completed", "cancelled"],
}
CUSTOMER_TRANSITIONS = {"pending": ["cancelled"], "confirmed": ["cancelled"]}


@role_required("customer")
def booking_create(request, property_id):
    prop = get_object_or_404(Property.objects.public().select_related("owner"), pk=property_id)
    form = BookingForm(request.POST or None, prop=prop, customer=request.user)
    if request.method == "POST" and form.is_valid():
        booking = form.save(commit=False)
        booking.property = prop
        booking.customer = request.user
        try:
            with transaction.atomic():
                booking.save()
        except IntegrityError:  # someone else took the slot a moment ago
            form.add_error(None, "Sorry, that slot was just taken. Please choose another one.")
        else:
            notify(prop.owner, "New visit request", f"{request.user.display_name} requested a visit to {prop.title} on {booking.date:%d %b %Y}, {booking.get_time_slot_display()}.", "/bookings/manage/", "booking")
            notify(request.user, "Visit request sent", f"Your request for {prop.title} on {booking.date:%d %b %Y} is awaiting confirmation.", "/bookings/mine/", "booking")
            log_activity(request, "booking_created", f"{prop.property_code} {booking.date} {booking.time_slot}")
            messages.success(request, "Visit request submitted! You'll be notified when the owner responds.")
            return redirect("bookings:mine")
    return render(request, "bookings/form.html", {"form": form, "p": prop, "today": timezone.localdate(), "max_date": timezone.localdate() + datetime.timedelta(days=60)})


@require_GET
def booked_slots(request, property_id):
    """AJAX helper: which time slots are taken (by this property or its owner) on a date?"""
    prop = get_object_or_404(Property.objects.public(), pk=property_id)
    try:
        day = datetime.date.fromisoformat(request.GET.get("date", ""))
    except ValueError:
        return JsonResponse({"error": "invalid date"}, status=400)
    taken = set(
        Booking.objects.filter(date=day, status__in=Booking.ACTIVE_STATUSES, property__owner=prop.owner_id).values_list("time_slot", flat=True)
    )
    now = timezone.localtime()
    if day == now.date():
        taken |= {slot for slot, _ in TIME_SLOTS if datetime.time.fromisoformat(slot) <= now.time()}
    return JsonResponse({"taken": sorted(taken)})


@role_required("customer")
def my_bookings(request):
    qs = Booking.objects.filter(customer=request.user).select_related("property", "property__owner").prefetch_related("property__images")
    status = request.GET.get("status", "")
    if status in Booking.Status.values:
        qs = qs.filter(status=status)
    page = Paginator(qs, 8).get_page(request.GET.get("page"))
    return render(request, "bookings/mine.html", {"page_obj": page, "status": status, "statuses": Booking.Status.choices, "today": timezone.localdate()})


@role_required("owner", "admin")
def manage_bookings(request):
    qs = Booking.objects.select_related("property", "customer", "property__owner")
    if not request.user.is_admin_role:
        qs = qs.filter(property__owner=request.user)
    status = request.GET.get("status", "")
    if status in Booking.Status.values:
        qs = qs.filter(status=status)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(property__title__icontains=q) | Q(customer__username__icontains=q))
    page = Paginator(qs, 10).get_page(request.GET.get("page"))
    for b in page:
        b.allowed = [(s, Booking.Status(s).label) for s in OWNER_TRANSITIONS.get(b.status, [])]
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "bookings/manage.html", {"page_obj": page, "status": status, "q": q, "statuses": Booking.Status.choices, "querystring": params.urlencode(), "transitions": OWNER_TRANSITIONS})


@require_POST
@role_required("owner", "admin", "customer")
def update_status(request, pk):
    booking = get_object_or_404(Booking.objects.select_related("property", "customer", "property__owner"), pk=pk)
    new_status = request.POST.get("status")
    user = request.user
    if user.is_customer_role:
        if booking.customer_id != user.id:
            raise PermissionDenied
        allowed = CUSTOMER_TRANSITIONS.get(booking.status, [])
    else:
        if not user.is_admin_role and booking.property.owner_id != user.id:
            raise PermissionDenied
        allowed = OWNER_TRANSITIONS.get(booking.status, [])
    if new_status not in allowed:
        messages.error(request, "That status change is not allowed.")
        return redirect_next(request, "bookings:manage")
    booking.status = new_status
    booking.save(update_fields=["status", "updated_at"])
    log_activity(request, "booking_" + new_status, f"Booking #{booking.pk} for {booking.property.property_code}")
    when = f"{booking.date:%d %b %Y}, {booking.get_time_slot_display()}"
    if user.is_customer_role:
        notify(booking.property.owner, "Visit cancelled", f"{user.display_name} cancelled the visit to {booking.property.title} ({when}).", "/bookings/manage/", "booking")
    else:
        notify(booking.customer, f"Visit {booking.get_status_display().lower()}", f"Your visit to {booking.property.title} ({when}) is now {booking.get_status_display().lower()}.", "/bookings/mine/", "booking")
    messages.success(request, f"Booking marked as {booking.get_status_display().lower()}.")
    default = "bookings:mine" if user.is_customer_role else "bookings:manage"
    return redirect_next(request, default)
