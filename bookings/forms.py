import datetime

from django import forms
from django.utils import timezone

from core.forms import BootstrapMixin

from .models import TIME_SLOTS, Booking

MAX_DAYS_AHEAD = 60


class BookingForm(BootstrapMixin, forms.ModelForm):
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))

    class Meta:
        model = Booking
        fields = ["date", "time_slot", "message"]
        widgets = {"message": forms.Textarea(attrs={"rows": 3, "placeholder": "Anything the owner should know? (optional)"})}

    def __init__(self, *args, prop=None, customer=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.prop = prop
        self.customer = customer

    def clean_date(self):
        day = self.cleaned_data["date"]
        today = timezone.localdate()
        if day < today:
            raise forms.ValidationError("Please choose a date that is today or later.")
        if day > today + datetime.timedelta(days=MAX_DAYS_AHEAD):
            raise forms.ValidationError(f"Visits can be booked up to {MAX_DAYS_AHEAD} days in advance.")
        return day

    def clean(self):
        cleaned = super().clean()
        day, slot = cleaned.get("date"), cleaned.get("time_slot")
        if not (day and slot and self.prop):
            return cleaned
        if not self.prop.is_available():
            raise forms.ValidationError("This property is no longer available for visits.")
        now = timezone.localtime()
        if day == now.date() and datetime.time.fromisoformat(slot) <= now.time():
            raise forms.ValidationError("That time slot has already passed today. Please pick a later slot.")
        active = Booking.objects.filter(status__in=Booking.ACTIVE_STATUSES, date=day, time_slot=slot)
        if active.filter(property=self.prop).exists():
            raise forms.ValidationError("This slot is already booked for the property. Please choose another slot.")
        if active.filter(property__owner=self.prop.owner).exists():
            raise forms.ValidationError("The owner already has another visit at this time. Please choose another slot.")
        if Booking.objects.filter(customer=self.customer, property=self.prop, date=day, status__in=Booking.ACTIVE_STATUSES).exists():
            raise forms.ValidationError("You already have a visit request for this property on that date.")
        return cleaned
