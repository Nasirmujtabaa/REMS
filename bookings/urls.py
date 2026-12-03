from django.urls import path

from . import views

app_name = "bookings"

urlpatterns = [
    path("new/<int:property_id>/", views.booking_create, name="create"),
    path("slots/<int:property_id>/", views.booked_slots, name="slots"),
    path("mine/", views.my_bookings, name="mine"),
    path("manage/", views.manage_bookings, name="manage"),
    path("<int:pk>/status/", views.update_status, name="update_status"),
]
