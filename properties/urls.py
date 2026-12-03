from django.urls import path

from . import views

app_name = "properties"

urlpatterns = [
    path("", views.property_list, name="list"),
    path("suggest/", views.search_suggest, name="suggest"),
    path("new/", views.property_create, name="create"),
    path("mine/", views.my_properties, name="mine"),
    path("favorites/", views.favorites, name="favorites"),
    path("compare/", views.compare, name="compare"),
    path("<int:pk>/", views.property_detail, name="detail"),
    path("<int:pk>/edit/", views.property_update, name="update"),
    path("<int:pk>/delete/", views.property_delete, name="delete"),
    path("<int:pk>/availability/", views.set_availability, name="availability"),
    path("<int:pk>/moderate/", views.moderate, name="moderate"),
    path("<int:pk>/favorite/", views.toggle_favorite, name="favorite"),
    path("<int:pk>/report/", views.report_property, name="report"),
    path("<int:pk>/action/", views.listing_action, name="listing_action"),
]
