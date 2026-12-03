from rest_framework import serializers

from .models import Property


class PropertySerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="category.name")
    price_display = serializers.CharField(source="display_price", read_only=True)
    cover_image = serializers.CharField(source="cover_url", read_only=True)

    class Meta:
        model = Property
        fields = [
            "id", "property_code", "title", "category", "listing_type", "price", "price_display", "city", "state",
            "location", "bedrooms", "bathrooms", "area_sqft", "furnishing", "has_parking", "availability",
            "is_verified", "cover_image",
        ]
