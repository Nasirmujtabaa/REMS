from django.urls import path

from bookings import views as booking_views
from dashboard import views as dashboard_views
from inquiries import views as inquiry_views
from properties import views as property_views

from . import views

app_name = "dealers"

urlpatterns = [
    path("", views.landing, name="landing"),
    path("register/", views.register, name="register"),
    path("login/", views.DealerLoginView.as_view(), name="login"),
    path("dashboard/", dashboard_views.owner_home, name="dashboard"),
    path("properties/", property_views.my_properties, name="properties"),
    path("properties/new/", property_views.property_create, name="property_add"),
    path("properties/<int:pk>/", views.property_detail, name="property_detail"),
    path("properties/<int:pk>/edit/", property_views.property_update, name="property_edit"),
    path("properties/<int:pk>/delete/", property_views.property_delete, name="property_delete"),
    path("properties/<int:pk>/action/", property_views.listing_action, name="listing_action"),
    path("enquiries/", inquiry_views.manage_inquiries, name="enquiries"),
    path("visits/", booking_views.manage_bookings, name="visits"),
    path("profile/<int:pk>/", views.public_profile, name="profile"),
]
