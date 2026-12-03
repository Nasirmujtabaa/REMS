def site(request):
    """Variables available in every template."""
    ctx = {
        "SITE_NAME": "EstateFlow",
        "SITE_TAGLINE": "Find Your Space. Manage Your Future.",
        "unread_notifications": 0,
        "recent_notifications": [],
    }
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        from notifications.models import Notification

        qs = Notification.objects.filter(user=user)
        ctx["unread_notifications"] = qs.filter(is_read=False).count()
        ctx["recent_notifications"] = list(qs[:5])
        if user.role == "owner":  # badges in the dealer sidebar
            from bookings.models import Booking
            from inquiries.models import Inquiry

            ctx["dealer_new_enquiries"] = Inquiry.objects.filter(property__owner=user, status="new").count()
            ctx["dealer_pending_visits"] = Booking.objects.filter(property__owner=user, status="pending").count()
    return ctx
