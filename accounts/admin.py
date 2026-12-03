from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.db.models import Count

from .models import User, UserProfile


@admin.register(User)
class EstateUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "phone", "business", "listings", "is_active", "date_joined")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("username", "email", "first_name", "last_name", "profile__phone", "profile__company_name")
    fieldsets = UserAdmin.fieldsets + (("EstateFlow role (owner = Dealer, customer = Buyer)", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + ((None, {"fields": ("email", "role")}),)
    list_select_related = ("profile",)

    def get_queryset(self, request):
        return super().get_queryset(request).annotate(_listings=Count("properties"))

    @admin.display(description="Phone")
    def phone(self, obj):
        return getattr(obj.profile, "phone", "")

    @admin.display(description="Business")
    def business(self, obj):
        return getattr(obj.profile, "company_name", "")

    @admin.display(description="Listings", ordering="_listings")
    def listings(self, obj):
        return obj._listings


admin.site.register(UserProfile)
