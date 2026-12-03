from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("django-admin/", admin.site.urls),  # raw Django admin (the custom admin dashboard is /dashboard/)
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("dealers/", include("dealers.urls")),
    path("properties/", include("properties.urls")),
    path("bookings/", include("bookings.urls")),
    path("inquiries/", include("inquiries.urls")),
    path("dashboard/", include("dashboard.urls")),
    path("chatbot/", include("chatbot.urls")),
    path("notifications/", include("notifications.urls")),
    path("api/properties/", include("properties.api_urls")),
]

handler403 = "core.views.error_403"
handler404 = "core.views.error_404"
handler500 = "core.views.error_500"

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
