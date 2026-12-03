from rest_framework.generics import ListAPIView, RetrieveAPIView

from .filters import search_properties
from .forms import PropertySearchForm
from .models import Property
from .serializers import PropertySerializer


class PropertyListAPI(ListAPIView):
    """GET /api/properties/ - public, read-only, same filters as the website."""

    serializer_class = PropertySerializer

    def get_queryset(self):
        qs = Property.objects.available().select_related("category").prefetch_related("images")
        form = PropertySearchForm(self.request.GET)
        if form.is_valid():
            qs = search_properties(qs, form.cleaned_data)
        return qs


class PropertyDetailAPI(RetrieveAPIView):
    serializer_class = PropertySerializer

    def get_queryset(self):
        return Property.objects.available().select_related("category").prefetch_related("images")
