from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.home, name="home"),
    path("admin/", views.admin_home, name="admin"),
    path("owner/", views.owner_home, name="owner"),
    path("customer/", views.customer_home, name="customer"),
    path("users/", views.manage_users, name="users"),
    path("users/<int:pk>/action/", views.user_action, name="user_action"),
    path("properties/", views.manage_properties, name="properties"),
    path("categories/", views.manage_categories, name="categories"),
    path("categories/<int:pk>/delete/", views.delete_category, name="category_delete"),
    path("logs/", views.activity_logs, name="logs"),
    path("export/<str:kind>/", views.export_csv, name="export"),
]
