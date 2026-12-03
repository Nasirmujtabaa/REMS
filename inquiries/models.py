from django.conf import settings
from django.db import models


class Inquiry(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        IN_PROGRESS = "in_progress", "In Progress"
        RESOLVED = "resolved", "Resolved"

    class Kind(models.TextChoices):
        BUY = "buy", "Purchase inquiry"
        RENT = "rent", "Rental inquiry"
        QUESTION = "question", "General question"

    property = models.ForeignKey("properties.Property", on_delete=models.CASCADE, related_name="inquiries")
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="inquiries")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.QUESTION)
    phone = models.CharField(max_length=16, blank=True)
    message = models.TextField(max_length=1500)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.NEW, db_index=True)
    response = models.TextField(max_length=1500, blank=True)
    responded_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name_plural = "inquiries"

    def __str__(self):
        return f"Inquiry #{self.pk} on {self.property_id}"
