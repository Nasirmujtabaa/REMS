from django.conf import settings
from django.db import models
from django.db.models import Q

TIME_SLOTS = [
    ("10:00", "10:00 AM - 11:00 AM"),
    ("11:00", "11:00 AM - 12:00 PM"),
    ("12:00", "12:00 PM - 01:00 PM"),
    ("14:00", "02:00 PM - 03:00 PM"),
    ("15:00", "03:00 PM - 04:00 PM"),
    ("16:00", "04:00 PM - 05:00 PM"),
    ("17:00", "05:00 PM - 06:00 PM"),
]


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Rejected"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    ACTIVE_STATUSES = ("pending", "confirmed")

    property = models.ForeignKey("properties.Property", on_delete=models.CASCADE, related_name="bookings")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    date = models.DateField()
    time_slot = models.CharField(max_length=5, choices=TIME_SLOTS)
    message = models.TextField(max_length=500, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "time_slot"]
        constraints = [
            # Database-level guard: one active booking per property/date/slot (also protects against race conditions)
            models.UniqueConstraint(
                fields=["property", "date", "time_slot"],
                condition=Q(status__in=["pending", "confirmed"]),
                name="uniq_active_booking_slot",
            ),
        ]
        indexes = [models.Index(fields=["date", "time_slot"])]

    def __str__(self):
        return f"Visit {self.property_id} on {self.date} {self.time_slot}"
