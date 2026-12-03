from django.contrib import admin, messages
from django.db.models import Count
from django.utils.html import format_html

from .models import Amenity, Favorite, Property, PropertyCategory, PropertyImage, PropertyReport, RecentlyViewed


def _thumb(url, height=48):
    return format_html('<img src="{}" style="height:{}px;width:{}px;object-fit:cover;border-radius:4px" alt="">', url, height, int(height * 1.5))


class ImageInline(admin.TabularInline):
    model = PropertyImage
    extra = 0
    fields = ("preview", "image", "image_url", "is_cover", "order", "caption")
    readonly_fields = ("preview",)

    @admin.display(description="Preview")
    def preview(self, obj):
        return _thumb(obj.url(), 60) if obj.pk else "-"


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ("thumb", "property_code", "title", "segment_label", "category", "city", "locality", "price_display", "approval_status", "availability", "owner", "photos")
    list_display_links = ("thumb", "property_code", "title")
    list_filter = ("approval_status", "availability", "listing_type", "category__segment", "category", "city", "is_verified", "is_featured")
    search_fields = ("title", "property_code", "city", "locality", "location", "address", "owner__username", "owner__email")
    list_select_related = ("category", "owner")
    raw_id_fields = ("owner",)
    date_hierarchy = "created_at"
    inlines = [ImageInline]
    actions = ["publish_selected", "reject_selected", "move_to_draft", "mark_verified"]
    readonly_fields = ("property_code", "area_sqft", "views_count", "created_at", "updated_at")

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related("images").annotate(_photos=Count("images"))

    @admin.display(description="Photo")
    def thumb(self, obj):
        return _thumb(obj.cover_url())

    @admin.display(description="Segment", ordering="category__segment")
    def segment_label(self, obj):
        return obj.category.get_segment_display()

    @admin.display(description="Price", ordering="price")
    def price_display(self, obj):
        return obj.display_price()

    @admin.display(description="Photos", ordering="_photos")
    def photos(self, obj):
        return obj._photos

    @admin.action(description="Publish (approve) selected listings")
    def publish_selected(self, request, queryset):
        done = skipped = 0
        for p in queryset.prefetch_related("images"):
            if not p.images.exists():
                skipped += 1
                continue
            p.approval_status, p.is_verified = Property.Approval.APPROVED, True
            p.save(update_fields=["approval_status", "is_verified", "updated_at"])
            done += 1
        if done:
            self.message_user(request, f"{done} listing(s) published.", messages.SUCCESS)
        if skipped:
            self.message_user(request, f"{skipped} listing(s) skipped because they have no photo.", messages.WARNING)

    @admin.action(description="Reject selected listings")
    def reject_selected(self, request, queryset):
        n = queryset.update(approval_status=Property.Approval.REJECTED)
        self.message_user(request, f"{n} listing(s) rejected.", messages.SUCCESS)

    @admin.action(description="Move selected listings back to draft (hide from buyers)")
    def move_to_draft(self, request, queryset):
        n = queryset.update(approval_status=Property.Approval.DRAFT)
        self.message_user(request, f"{n} listing(s) moved to draft.", messages.SUCCESS)

    @admin.action(description="Mark selected listings as verified")
    def mark_verified(self, request, queryset):
        self.message_user(request, f"{queryset.update(is_verified=True)} listing(s) verified.", messages.SUCCESS)


@admin.register(PropertyCategory)
class PropertyCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "segment", "has_rooms", "slug")
    list_filter = ("segment", "has_rooms")
    search_fields = ("name",)


@admin.register(PropertyReport)
class PropertyReportAdmin(admin.ModelAdmin):
    list_display = ("id", "property", "reporter", "reason", "status", "created_at")
    list_filter = ("status", "reason")
    search_fields = ("property__title", "property__property_code", "reporter__username", "details")
    raw_id_fields = ("property", "reporter")
    actions = ["unpublish_and_mark_reviewed", "dismiss_reports"]

    @admin.action(description="Unpublish the reported listings (move to draft) and mark reports as acted on")
    def unpublish_and_mark_reviewed(self, request, queryset):
        for report in queryset.select_related("property"):
            Property.objects.filter(pk=report.property_id).update(approval_status=Property.Approval.DRAFT)
        n = queryset.update(status=PropertyReport.Status.REVIEWED)
        self.message_user(request, f"{n} report(s) processed; listings unpublished.", messages.SUCCESS)

    @admin.action(description="Dismiss selected reports")
    def dismiss_reports(self, request, queryset):
        self.message_user(request, f"{queryset.update(status=PropertyReport.Status.DISMISSED)} report(s) dismissed.", messages.SUCCESS)


@admin.register(PropertyImage)
class PropertyImageAdmin(admin.ModelAdmin):
    list_display = ("preview", "property", "is_cover", "order")
    list_filter = ("is_cover",)
    raw_id_fields = ("property",)

    @admin.display(description="Preview")
    def preview(self, obj):
        return _thumb(obj.url())


admin.site.register(Amenity)
admin.site.register(Favorite)
admin.site.register(RecentlyViewed)
