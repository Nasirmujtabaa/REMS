from django.contrib import admin

from .models import ActivityLog, ContactMessage

admin.site.register(ActivityLog)
admin.site.register(ContactMessage)
