from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from accounts.decorators import admin_required, role_required
from core.utils import log_activity, redirect_next
from notifications.utils import notify, notify_admins

from .filters import search_properties
from .forms import PropertyForm, PropertySearchForm
from .imaging import normalized_content_file
from .models import Favorite, Property, PropertyCategory, PropertyImage, PropertyReport, RecentlyViewed


def get_fav_ids(user):
    """IDs of the properties a user has favourited (empty set for anonymous users)."""
    if user is not None and user.is_authenticated:
        return set(Favorite.objects.filter(user=user).values_list("property_id", flat=True))
    return set()


def _can_manage(user, prop):
    """Ownership rule enforced on the server: the dealer who owns the property, or an administrator."""
    return user.is_authenticated and (user.is_admin_role or prop.owner_id == user.id)


def _owned_or_403(user, prop):
    if not _can_manage(user, prop):
        raise PermissionDenied


def _status_for_submit(user):
    """Status a submitted listing receives: admins and 'no approval needed' mode publish instantly."""
    if user.is_admin_role or not settings.LISTINGS_REQUIRE_APPROVAL:
        return Property.Approval.APPROVED
    return Property.Approval.PENDING


def _store_image(prop, upload, is_cover, order):
    """Normalise the photo (3:2, no distortion) and save it as a PropertyImage row."""
    try:
        content = normalized_content_file(upload, name_hint=prop.property_code or "property")
    except Exception:  # unreadable by the normaliser -> keep the validated original
        upload.seek(0)
        content = upload
    return PropertyImage.objects.create(property=prop, image=content, is_cover=is_cover, order=order, caption=prop.title[:120])


def _save_images(prop, main, extras):
    order = prop.images.count()
    if main:
        prop.images.filter(is_cover=True).update(is_cover=False)
        _store_image(prop, main, True, 0)
        order += 1
    for f in extras:
        _store_image(prop, f, False, order)
        order += 1
    if prop.images.exists() and not prop.images.filter(is_cover=True).exists():
        first = prop.images.first()
        first.is_cover = True
        first.save(update_fields=["is_cover"])


# ------------------------------------------------------------------ public pages
def property_list(request):
    """Public listings: only PUBLISHED listings are shown, and only AVAILABLE ones unless the visitor
    explicitly asks to see sold/rented ones through the availability filter."""
    form = PropertySearchForm(request.GET or None)
    valid = form.is_valid()
    data = form.cleaned_data if valid else {}
    base = Property.objects.public() if data.get("availability") else Property.objects.available()
    qs = base.select_related("category", "owner").prefetch_related("images")
    qs = search_properties(qs, data) if valid else qs.order_by("-created_at")
    paginator = Paginator(qs, 9)
    page = paginator.get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    context = {
        "form": form,
        "page_obj": page,
        "total": paginator.count,
        "querystring": params.urlencode(),
        "fav_ids": get_fav_ids(request.user),
        "categories": PropertyCategory.objects.all(),
    }
    return render(request, "properties/list.html", context)


def property_detail(request, pk):
    prop = get_object_or_404(Property.objects.select_related("category", "owner", "owner__profile").prefetch_related("images", "amenities"), pk=pk)
    is_manager = _can_manage(request.user, prop)
    if prop.approval_status != Property.Approval.APPROVED and not is_manager:
        raise PermissionDenied  # unpublished listings are visible only to the dealer who owns them and admins
    if not is_manager:
        Property.objects.filter(pk=prop.pk).update(views_count=F("views_count") + 1)
        prop.views_count += 1
    if request.user.is_authenticated and request.user.is_customer_role:
        RecentlyViewed.objects.update_or_create(user=request.user, property=prop)
    similar = (
        Property.objects.available()
        .filter(Q(city=prop.city) | Q(category=prop.category))
        .exclude(pk=prop.pk)
        .select_related("category")
        .prefetch_related("images")
        .order_by("-is_verified", "-created_at")[:3]
    )
    already_reported = request.user.is_authenticated and PropertyReport.objects.filter(property=prop, reporter=request.user, status="open").exists()
    context = {
        "p": prop,
        "gallery": prop.gallery(),
        "similar": similar,
        "is_manager": is_manager,
        "fav_ids": get_fav_ids(request.user),
        "report_reasons": PropertyReport.Reason.choices,
        "already_reported": already_reported,
        "price_per_sqft": prop.price_per_sqft(),
    }
    return render(request, "properties/detail.html", context)


@require_GET
def search_suggest(request):
    """Autocomplete for the search boxes: cities, localities and titles from published listings."""
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"results": []})
    qs = Property.objects.available()
    results = []
    for field in ("city", "locality", "location", "title"):
        values = qs.filter(**{f"{field}__icontains": q}).exclude(**{field: ""}).values_list(field, flat=True).distinct()[:5]
        for v in values:
            if v not in results:
                results.append(v)
    return JsonResponse({"results": results[:8]})


# ------------------------------------------------------------------ dealer / admin CRUD
def _intent(request):
    return "draft" if request.POST.get("intent") == "draft" else "submit"


@role_required("owner", "admin")
def property_create(request):
    form = PropertyForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        intent = _intent(request)
        main, extras = form.cleaned_data.get("main_image"), form.cleaned_data["images"]
        if intent == "submit" and not (main or extras):
            form.add_error("main_image", "Upload at least one photo to submit this listing (or choose 'Save as draft').")
        else:
            with transaction.atomic():
                prop = form.save(commit=False)
                prop.owner = request.user
                prop.approval_status = Property.Approval.DRAFT if intent == "draft" else _status_for_submit(request.user)
                prop.save()
                form.save_m2m()
                _save_images(prop, main, extras)
            log_activity(request, "property_created", f"{prop.property_code} {prop.title} [{prop.approval_status}]")
            if prop.approval_status == Property.Approval.PENDING:
                notify_admins("New listing awaiting approval", f"{prop.title} ({prop.property_code}) was submitted by {request.user.display_name}.", "/dashboard/properties/?approval=pending", "property")
                messages.success(request, "Listing submitted! It will go live once an administrator approves it.")
            elif prop.approval_status == Property.Approval.DRAFT:
                messages.success(request, "Draft saved. Submit it for publication whenever you are ready.")
            else:
                messages.success(request, "Listing published - buyers can see it now.")
            return redirect("dealers:property_detail", pk=prop.pk)
    return render(request, "properties/form.html", {"form": form, "mode": "create", "require_approval": settings.LISTINGS_REQUIRE_APPROVAL})


@role_required("owner", "admin")
def property_update(request, pk):
    prop = get_object_or_404(Property, pk=pk)
    _owned_or_403(request.user, prop)  # a dealer can never edit another dealer's property
    form = PropertyForm(request.POST or None, request.FILES or None, instance=prop)
    if request.method == "POST" and form.is_valid():
        intent = _intent(request)
        main, extras = form.cleaned_data.get("main_image"), form.cleaned_data["images"]
        delete_ids = [int(i) for i in request.POST.getlist("delete_images") if i.isdigit()]
        remaining = prop.images.exclude(pk__in=delete_ids).count()
        if intent == "submit" and remaining + (1 if main else 0) + len(extras) < 1:
            form.add_error("main_image", "A listing needs at least one photo before it can be submitted or published.")
        else:
            with transaction.atomic():
                prop = form.save(commit=False)
                if intent == "draft":
                    prop.approval_status = Property.Approval.DRAFT
                elif prop.approval_status in (Property.Approval.DRAFT, Property.Approval.REJECTED):
                    prop.approval_status = _status_for_submit(request.user)  # (re)submission
                prop.save()
                form.save_m2m()
                for img in prop.images.filter(pk__in=delete_ids):
                    if img.image:
                        img.image.delete(save=False)
                    img.delete()
                _save_images(prop, main, extras)
                cover_id = request.POST.get("cover_image", "")
                if cover_id.isdigit() and not main and prop.images.filter(pk=cover_id).exists():
                    prop.images.update(is_cover=False)
                    prop.images.filter(pk=cover_id).update(is_cover=True)
                elif prop.images.exists() and not prop.images.filter(is_cover=True).exists():
                    first = prop.images.first()
                    first.is_cover = True
                    first.save(update_fields=["is_cover"])
            log_activity(request, "property_updated", f"{prop.property_code} {prop.title} [{prop.approval_status}]")
            if prop.approval_status == Property.Approval.PENDING:
                notify_admins("Listing awaiting approval", f"{prop.title} ({prop.property_code}) was (re)submitted.", "/dashboard/properties/?approval=pending", "property")
            messages.success(request, "Property updated.")
            return redirect("dealers:property_detail", pk=prop.pk)
    return render(request, "properties/form.html", {"form": form, "mode": "edit", "p": prop, "images": prop.images.all(), "require_approval": settings.LISTINGS_REQUIRE_APPROVAL})


@require_POST
@role_required("owner", "admin")
def property_delete(request, pk):
    prop = get_object_or_404(Property, pk=pk)
    _owned_or_403(request.user, prop)
    log_activity(request, "property_deleted", f"{prop.property_code} {prop.title}")
    for img in prop.images.all():
        if img.image:
            img.image.delete(save=False)
    prop.delete()
    messages.success(request, "Property deleted.")
    return redirect_next(request, "dealers:properties")


@role_required("owner", "admin")
def my_properties(request):
    qs = Property.objects.filter(owner=request.user).select_related("category").prefetch_related("images").annotate(
        fav_count=Count("favorited_by", distinct=True), inquiry_count=Count("inquiries", distinct=True)
    )
    status = request.GET.get("status", "")
    if status in ("draft", "pending", "rejected"):
        qs = qs.filter(approval_status=status)
    elif status == "published":
        qs = qs.filter(approval_status="approved", availability="available")
    elif status in ("sold", "rented"):
        qs = qs.filter(availability=status)
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(city__icontains=q) | Q(property_code__icontains=q))
    page = Paginator(qs, 8).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    tabs = [("", "All"), ("published", "Published"), ("pending", "Pending approval"), ("draft", "Drafts"), ("rejected", "Rejected"), ("sold", "Sold"), ("rented", "Rented")]
    return render(request, "properties/mine.html", {"page_obj": page, "status": status, "q": q, "tabs": tabs, "querystring": params.urlencode()})


@require_POST
@role_required("owner", "admin")
def set_availability(request, pk):
    prop = get_object_or_404(Property, pk=pk)
    _owned_or_403(request.user, prop)
    value = request.POST.get("availability")
    if value not in Property.Availability.values:
        messages.error(request, "Invalid status.")
        return redirect_next(request, "dealers:properties")
    _apply_availability(request, prop, value)
    return redirect_next(request, "dealers:properties")


def _apply_availability(request, prop, value):
    prop.availability = value
    prop.save(update_fields=["availability", "updated_at"])
    log_activity(request, "availability_changed", f"{prop.property_code} -> {value}")
    if value != Property.Availability.AVAILABLE:
        for fav in Favorite.objects.filter(property=prop).exclude(user=request.user).select_related("user"):
            notify(fav.user, "A saved property is no longer available", f"{prop.title} was marked as {prop.get_availability_display().lower()}.", f"/properties/{prop.pk}/", "property")
    messages.success(request, f"Marked as {prop.get_availability_display().lower()}.")


@require_POST
@role_required("owner", "admin")
def listing_action(request, pk):
    """One endpoint for the status buttons on the dealer pages: submit | draft | available | sold | rented."""
    prop = get_object_or_404(Property, pk=pk)
    _owned_or_403(request.user, prop)
    action = request.POST.get("action", "")
    if action == "submit":
        if not prop.images.exists():
            messages.error(request, "Add at least one photo before submitting this listing.")
        elif prop.approval_status in (Property.Approval.DRAFT, Property.Approval.REJECTED):
            prop.approval_status = _status_for_submit(request.user)
            prop.save(update_fields=["approval_status", "updated_at"])
            log_activity(request, "listing_submitted", f"{prop.property_code} -> {prop.approval_status}")
            if prop.approval_status == Property.Approval.PENDING:
                notify_admins("Listing awaiting approval", f"{prop.title} ({prop.property_code}) was submitted.", "/dashboard/properties/?approval=pending", "property")
                messages.success(request, "Submitted for approval.")
            else:
                messages.success(request, "Listing published.")
        else:
            messages.info(request, "This listing is already submitted or published.")
    elif action == "draft":
        prop.approval_status = Property.Approval.DRAFT
        prop.save(update_fields=["approval_status", "updated_at"])
        log_activity(request, "listing_unpublished", prop.property_code)
        messages.success(request, "Listing moved back to drafts and hidden from buyers.")
    elif action in Property.Availability.values:
        _apply_availability(request, prop, action)
    else:
        messages.error(request, "Unknown action.")
    return redirect_next(request, "dealers:properties")


@require_POST
@admin_required
def moderate(request, pk):
    """Admin approves (publishes) or rejects a submitted listing."""
    prop = get_object_or_404(Property, pk=pk)
    action = request.POST.get("action")
    if action not in ("approve", "reject"):
        messages.error(request, "Invalid action.")
        return redirect("dashboard:properties")
    if action == "approve" and not prop.images.exists():
        messages.error(request, "This listing has no photos, so it cannot be published yet.")
        return redirect_next(request, "dashboard:properties")
    prop.approval_status = Property.Approval.APPROVED if action == "approve" else Property.Approval.REJECTED
    if action == "approve":
        prop.is_verified = True
    prop.save(update_fields=["approval_status", "is_verified", "updated_at"])
    log_activity(request, f"property_{action}d", f"{prop.property_code} {prop.title}")
    notify(prop.owner, f"Listing {prop.status_label().lower()}", f"Your listing '{prop.title}' was {prop.status_label().lower()}.", f"/dealers/properties/{prop.pk}/", "property")
    messages.success(request, f"Listing {prop.status_label().lower()}.")
    return redirect_next(request, "dashboard:properties")


# ------------------------------------------------------------------ favourites, compare, reports
@require_POST
def toggle_favorite(request, pk):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "login_required"}, status=401)
    prop = get_object_or_404(Property.objects.public(), pk=pk)
    fav, created = Favorite.objects.get_or_create(user=request.user, property=prop)
    if not created:
        fav.delete()
    return JsonResponse({"favorited": created, "count": Favorite.objects.filter(user=request.user).count()})


@login_required
def favorites(request):
    items = (
        Favorite.objects.filter(user=request.user)
        .select_related("property", "property__category")
        .prefetch_related("property__images")
    )
    return render(request, "properties/favorites.html", {"items": items, "fav_ids": get_fav_ids(request.user)})


def compare(request):
    ids = [int(i) for i in request.GET.getlist("ids") if i.isdigit()][:3]
    props = list(Property.objects.public().filter(pk__in=ids).select_related("category").prefetch_related("images", "amenities"))
    return render(request, "properties/compare.html", {"props": props})


@require_POST
@login_required
def report_property(request, pk):
    prop = get_object_or_404(Property.objects.public(), pk=pk)
    reason = request.POST.get("reason", "")
    if reason not in PropertyReport.Reason.values:
        messages.error(request, "Please choose a reason for the report.")
        return redirect("properties:detail", pk=pk)
    if prop.owner_id == request.user.id:
        messages.error(request, "You cannot report your own listing.")
        return redirect("properties:detail", pk=pk)
    try:
        with transaction.atomic():
            PropertyReport.objects.create(property=prop, reporter=request.user, reason=reason, details=request.POST.get("details", "")[:1000])
    except IntegrityError:
        messages.info(request, "You have already reported this listing - our team is reviewing it.")
        return redirect("properties:detail", pk=pk)
    notify_admins("Listing reported", f"{prop.title} ({prop.property_code}) was reported: {PropertyReport.Reason(reason).label}.", "/django-admin/properties/propertyreport/", "property")
    log_activity(request, "listing_reported", f"{prop.property_code} {reason}")
    messages.success(request, "Thank you - the listing has been reported to our moderators.")
    return redirect("properties:detail", pk=pk)
