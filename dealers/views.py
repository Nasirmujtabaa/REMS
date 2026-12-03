from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.views import LoginView
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy

from accounts.decorators import role_required
from accounts.forms import LoginForm
from accounts.models import User
from bookings.models import Booking
from core.utils import log_activity
from inquiries.models import Inquiry
from properties.models import Property
from properties.views import _owned_or_403, get_fav_ids

from .forms import DealerRegisterForm


def landing(request):
    """'For Dealers' page: pitch + live numbers from the database + register / login buttons."""
    published = Property.objects.available()
    context = {
        "stats": {
            "listings": published.count(),
            "dealers": User.objects.filter(role=User.Role.OWNER, is_active=True).count(),
            "cities": published.values("city").distinct().count(),
        },
    }
    return render(request, "dealers/landing.html", context)


def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    form = DealerRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="accounts.backends.EmailOrUsernameBackend")
        log_activity(request, "dealer_register", f"New dealer account: {user.username}", user=user)
        messages.success(request, "Welcome to EstateFlow! Your dealer account is ready - add your first property.")
        return redirect("dealers:dashboard")
    return render(request, "dealers/register.html", {"form": form})


class DealerLoginView(LoginView):
    """Dealer sign-in. Accounts of other roles are refused here and pointed to the right login page."""

    template_name = "dealers/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = False
    next_page = reverse_lazy("dealers:dashboard")

    def form_valid(self, form):
        if form.get_user().role != User.Role.OWNER:
            form.add_error(None, "This is the dealer sign-in. Buyers and administrators please use the regular login page.")
            return self.form_invalid(form)
        return super().form_valid(form)


@role_required("owner", "admin")
def property_detail(request, pk):
    """A dealer's management view of ONE of their own properties."""
    prop = get_object_or_404(Property.objects.select_related("category").prefetch_related("images", "amenities"), pk=pk)
    _owned_or_403(request.user, prop)  # ownership enforced on the server
    enquiries = Inquiry.objects.filter(property=prop).select_related("customer")[:5]
    visits = Booking.objects.filter(property=prop, status__in=Booking.ACTIVE_STATUSES).select_related("customer").order_by("date", "time_slot")[:5]
    stats = [
        ("Views", prop.views_count),
        ("Saved by buyers", prop.favorited_by.count()),
        ("Enquiries", Inquiry.objects.filter(property=prop).count()),
        ("Pending visits", Booking.objects.filter(property=prop, status="pending").count()),
    ]
    return render(request, "dealers/property_detail.html", {"p": prop, "gallery": prop.gallery(), "enquiries": enquiries, "visits": visits, "stats": stats, "is_admin": request.user.is_admin_role})


def public_profile(request, pk):
    """Public dealer page: business details + this dealer's published, available properties."""
    dealer = get_object_or_404(User.objects.select_related("profile"), pk=pk, role=User.Role.OWNER, is_active=True)
    qs = Property.objects.available().filter(owner=dealer).select_related("category").prefetch_related("images")
    page = Paginator(qs, 9).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    return render(request, "dealers/profile.html", {"dealer": dealer, "page_obj": page, "total": page.paginator.count, "querystring": params.urlencode(), "fav_ids": get_fav_ids(request.user)})
