from django.urls import path

from . import api

urlpatterns = [
    path("", api.PropertyListAPI.as_view(), name="api-list"),
    path("<int:pk>/", api.PropertyDetailAPI.as_view(), name="api-detail"),
]
