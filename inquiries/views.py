from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import role_required
from core.models import ContactMessage
from core.utils import log_activity, redirect_next
from notifications.utils import notify
from properties.models import Property

from .forms import InquiryForm, RespondForm
from .models import Inquiry


@role_required("customer")
def inquiry_create(request, property_id):
    prop = get_object_or_404(Property.objects.public().select_related("owner"), pk=property_id)
    initial = {"kind": "rent" if prop.listing_type == "rent" else "buy", "phone": request.user.profile.phone}
    form = InquiryForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        inquiry = form.save(commit=False)
        inquiry.property = prop
        inquiry.customer = request.user
        inquiry.save()
        notify(prop.owner, "New inquiry", f"{request.user.display_name} asked about {prop.title}.", "/inquiries/manage/", "inquiry")
        log_activity(request, "inquiry_created", f"{prop.property_code}")
        messages.success(request, "Your inquiry has been sent. You can track it under 'My inquiries'.")
        return redirect("inquiries:mine")
    return render(request, "inquiries/form.html", {"form": form, "p": prop})


@role_required("customer")
def my_inquiries(request):
    qs = Inquiry.objects.filter(customer=request.user).select_related("property", "property__owner")
    page = Paginator(qs, 8).get_page(request.GET.get("page"))
    return render(request, "inquiries/mine.html", {"page_obj": page})


@role_required("owner", "admin")
def manage_inquiries(request):
    qs = Inquiry.objects.select_related("property", "customer", "customer__profile")
    if not request.user.is_admin_role:
        qs = qs.filter(property__owner=request.user)
    status = request.GET.get("status", "")
    if status in Inquiry.Status.values:
        qs = qs.filter(status=status)
    page = Paginator(qs, 8).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    context = {"page_obj": page, "status": status, "statuses": Inquiry.Status.choices, "querystring": params.urlencode()}
    if request.user.is_admin_role:
        context["contact_messages"] = ContactMessage.objects.all()[:10]
    return render(request, "inquiries/manage.html", context)


@require_POST
@role_required("owner", "admin")
def respond(request, pk):
    inquiry = get_object_or_404(Inquiry.objects.select_related("property", "customer"), pk=pk)
    if not request.user.is_admin_role and inquiry.property.owner_id != request.user.id:
        raise PermissionDenied
    form = RespondForm(request.POST, instance=inquiry)
    if form.is_valid():
        inquiry = form.save(commit=False)
        if inquiry.response and not inquiry.responded_at:
            inquiry.responded_at = timezone.now()
        inquiry.save()
        notify(inquiry.customer, "Update on your inquiry", f"Your inquiry about {inquiry.property.title} is now '{inquiry.get_status_display()}'.", "/inquiries/mine/", "inquiry")
        log_activity(request, "inquiry_updated", f"#{inquiry.pk} -> {inquiry.status}")
        messages.success(request, "Inquiry updated and the customer was notified.")
    else:
        messages.error(request, "Could not update the inquiry. Please check the form.")
    return redirect_next(request, "inquiries:manage")


@require_POST
@role_required("admin")
def handle_contact(request, pk):
    msg = get_object_or_404(ContactMessage, pk=pk)
    msg.is_handled = not msg.is_handled
    msg.save(update_fields=["is_handled"])
    return redirect("inquiries:manage")
