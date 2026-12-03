from .models import ActivityLog


def get_client_ip(request):
    """Use REMOTE_ADDR only (X-Forwarded-For can be spoofed unless behind a trusted proxy)."""
    return request.META.get("REMOTE_ADDR")


def log_activity(request, action, detail="", user=None):
    """Record an entry in the activity log. `request` may be None (e.g. management commands)."""
    actor = user or (request.user if request is not None and request.user.is_authenticated else None)
    ActivityLog.objects.create(
        user=actor,
        action=action,
        detail=detail[:255],
        ip_address=get_client_ip(request) if request is not None else None,
    )


def redirect_next(request, default):
    """redirect() to the POSTed/GET 'next' URL only if it is a safe, same-site path (prevents open redirects)."""
    from django.shortcuts import redirect
    from django.utils.http import url_has_allowed_host_and_scheme

    target = request.POST.get("next") or request.GET.get("next") or ""
    if target.startswith("/") and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect(default)
