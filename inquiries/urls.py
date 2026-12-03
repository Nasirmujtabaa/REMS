from django.urls import path

from . import views

app_name = "inquiries"

urlpatterns = [
    path("new/<int:property_id>/", views.inquiry_create, name="create"),
    path("mine/", views.my_inquiries, name="mine"),
    path("manage/", views.manage_inquiries, name="manage"),
    path("<int:pk>/respond/", views.respond, name="respond"),
    path("contact/<int:pk>/toggle/", views.handle_contact, name="toggle_contact"),
]
