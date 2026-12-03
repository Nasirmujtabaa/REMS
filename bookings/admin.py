from django.contrib import admin

from .models import Booking


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("property", "customer", "date", "time_slot", "status")
    list_filter = ("status", "date")
