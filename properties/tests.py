import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from core.tests_helpers import image_file, make_property, make_user
from properties.models import Favorite, Property, PropertyCategory
from properties.setup import ensure_categories
from properties.utils import format_inr

MEDIA = tempfile.gettempdir() + "/ef_test_media"


class PriceFormatTests(TestCase):
    def test_formats(self):
        self.assertEqual(format_inr(6800000), "₹68 L")
        self.assertEqual(format_inr(38500000), "₹3.85 Cr")
        self.assertEqual(format_inr(42000, "rent"), "₹42,000/mo")
        self.assertEqual(format_inr(185000, "rent"), "₹1,85,000/mo")


class ModelBehaviourTests(TestCase):
    def test_area_unit_is_converted_to_sqft(self):
        owner = make_user("o", "owner")
        p = make_property(owner, area_value=1, area_unit="acre", area_sqft=1)
        self.assertEqual(p.area_sqft, 43560)
        self.assertIn("acre", p.display_area())

    def test_status_labels(self):
        owner = make_user("o", "owner")
        self.assertEqual(make_property(owner, approval_status="draft").status_label(), "Draft")
        self.assertEqual(make_property(owner).status_key(), "published")
        self.assertEqual(make_property(owner, availability="sold").status_key(), "sold")

    def test_default_categories_have_segments(self):
        ensure_categories()
        self.assertEqual(PropertyCategory.objects.get(slug="office-space").segment, "commercial")
        self.assertFalse(PropertyCategory.objects.get(slug="plots").has_rooms)
        self.assertEqual(PropertyCategory.objects.get(slug="villas").segment, "residential")

    def test_missing_image_falls_back_to_placeholder(self):
        p = make_property(make_user("o", "owner"), with_image=False)
        self.assertIn("placeholder.svg", p.cover_url())


@override_settings(MEDIA_ROOT=MEDIA, LISTINGS_REQUIRE_APPROVAL=True)
class PropertyCrudTests(TestCase):
    def setUp(self):
        ensure_categories()
        self.owner = make_user("owner", "owner")
        self.other = make_user("other", "owner")
        self.admin = make_user("admin2", "admin")
        self.cat = PropertyCategory.objects.get(slug="apartments")
        self.payload = {
            "title": "New Flat", "description": "Lovely", "segment": "residential", "category": self.cat.pk, "listing_type": "sale",
            "price": 5000000, "city": "Bengaluru", "locality": "Hebbal", "location": "Hebbal", "address": "", "state": "Karnataka",
            "postal_code": "560024", "bedrooms": 2, "bathrooms": 2, "balconies": 1, "area_value": 1000, "area_unit": "sqft",
            "furnishing": "semi", "availability": "available", "intent": "submit"}

    def login(self, name):
        self.client.login(username=name, password="Str0ng!Pass123")

    def test_owner_creates_property_pending_with_images(self):
        self.login("owner")
        resp = self.client.post(reverse("dealers:property_add"), {**self.payload, "main_image": image_file("a.png"), "images": [image_file("b.png")]})
        p = Property.objects.get(title="New Flat")
        self.assertRedirects(resp, reverse("dealers:property_detail", args=[p.pk]), fetch_redirect_response=False)
        self.assertEqual((p.approval_status, p.owner), ("pending", self.owner))
        self.assertEqual(p.images.count(), 2)
        self.assertEqual(p.images.filter(is_cover=True).count(), 1)
        self.assertTrue(p.property_code.startswith("EF-"))
        self.assertEqual(p.area_sqft, 1000)

    def test_submit_requires_image_but_draft_does_not(self):
        self.login("owner")
        resp = self.client.post(reverse("dealers:property_add"), self.payload)
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Property.objects.filter(title="New Flat").exists())
        self.client.post(reverse("dealers:property_add"), {**self.payload, "intent": "draft"})
        self.assertEqual(Property.objects.get(title="New Flat").approval_status, "draft")

    def test_invalid_upload_rejected(self):
        self.login("owner")
        bad = SimpleUploadedFile("evil.exe", b"MZ....", content_type="application/octet-stream")
        fake = SimpleUploadedFile("fake.png", b"not really an image", content_type="image/png")
        for f in (bad, fake):
            resp = self.client.post(reverse("dealers:property_add"), {**self.payload, "main_image": f})
            self.assertEqual(resp.status_code, 200)
        self.assertFalse(Property.objects.filter(title="New Flat").exists())

    def test_invalid_price_pin_area_rejected(self):
        self.login("owner")
        for bad in ({"price": 0}, {"postal_code": "12"}, {"area_value": 0}):
            resp = self.client.post(reverse("dealers:property_add"), {**self.payload, **bad, "main_image": image_file()})
            self.assertEqual(resp.status_code, 200)
        self.assertFalse(Property.objects.filter(title="New Flat").exists())

    def test_conditional_fields_commercial_vs_residential(self):
        self.login("owner")
        office = PropertyCategory.objects.get(slug="office-space")
        # commercial: bedrooms not required
        ok = {**self.payload, "title": "Office X", "segment": "commercial", "category": office.pk, "bedrooms": "", "balconies": "", "main_image": image_file()}
        self.client.post(reverse("dealers:property_add"), ok)
        self.assertEqual(Property.objects.get(title="Office X").bedrooms, 0)
        # residential apartment: bedrooms required
        resp = self.client.post(reverse("dealers:property_add"), {**self.payload, "title": "No beds", "bedrooms": "", "main_image": image_file()})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Property.objects.filter(title="No beds").exists())
        # segment / type mismatch
        resp = self.client.post(reverse("dealers:property_add"), {**self.payload, "title": "Mismatch", "segment": "commercial", "main_image": image_file()})
        self.assertFalse(Property.objects.filter(title="Mismatch").exists())

    def test_owner_edits_own_property_but_not_others(self):
        p = make_property(self.owner)
        self.login("other")
        self.assertEqual(self.client.get(reverse("dealers:property_edit", args=[p.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("dealers:property_edit", args=[p.pk]), {**self.payload, "title": "Hacked"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("dealers:property_delete", args=[p.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse("dealers:listing_action", args=[p.pk]), {"action": "sold"}).status_code, 403)
        self.assertEqual(self.client.post(reverse("properties:availability", args=[p.pk]), {"availability": "sold"}).status_code, 403)
        self.assertEqual(self.client.get(reverse("dealers:property_detail", args=[p.pk])).status_code, 403)
        self.login("owner")
        resp = self.client.post(reverse("dealers:property_edit", args=[p.pk]), {**self.payload, "title": "Renamed"})
        self.assertRedirects(resp, reverse("dealers:property_detail", args=[p.pk]), fetch_redirect_response=False)
        p.refresh_from_db()
        self.assertEqual(p.title, "Renamed")

    def test_edit_adds_images_and_deletes_unwanted(self):
        p = make_property(self.owner)
        old = p.images.first()
        self.login("owner")
        self.client.post(reverse("dealers:property_edit", args=[p.pk]), {**self.payload, "images": [image_file("n.png")], "delete_images": [old.pk]})
        p.refresh_from_db()
        self.assertEqual(p.images.count(), 1)
        self.assertTrue(p.images.first().is_cover)  # promoted automatically
        self.assertNotEqual(p.images.first().pk, old.pk)

    def test_delete_requires_post(self):
        p = make_property(self.owner)
        self.login("owner")
        self.assertEqual(self.client.get(reverse("dealers:property_delete", args=[p.pk])).status_code, 405)
        self.client.post(reverse("dealers:property_delete", args=[p.pk]))
        self.assertFalse(Property.objects.filter(pk=p.pk).exists())

    def test_admin_approves_and_owner_is_notified(self):
        p = make_property(self.owner, approval_status="pending")
        self.login("admin2")
        self.client.post(reverse("properties:moderate", args=[p.pk]), {"action": "approve"})
        p.refresh_from_db()
        self.assertEqual(p.approval_status, "approved")
        self.assertTrue(p.is_verified)
        self.assertTrue(self.owner.notifications.filter(title__icontains="published").exists())

    def test_cannot_publish_listing_without_photo(self):
        p = make_property(self.owner, approval_status="pending", with_image=False)
        self.login("admin2")
        self.client.post(reverse("properties:moderate", args=[p.pk]), {"action": "approve"})
        p.refresh_from_db()
        self.assertEqual(p.approval_status, "pending")

    def test_owner_cannot_approve_own_listing(self):
        p = make_property(self.owner, approval_status="pending")
        self.login("owner")
        self.assertEqual(self.client.post(reverse("properties:moderate", args=[p.pk]), {"action": "approve"}).status_code, 403)

    def test_unpublished_listing_hidden_from_public(self):
        for status in ("pending", "draft", "rejected"):
            p = make_property(self.owner, approval_status=status, title=f"Secret {status}")
            self.assertEqual(self.client.get(reverse("properties:detail", args=[p.pk])).status_code, 403)
            self.assertNotContains(self.client.get(reverse("properties:list")), f"Secret {status}")
        self.login("owner")
        self.assertEqual(self.client.get(reverse("properties:detail", args=[p.pk])).status_code, 200)

    def test_mark_as_sold_hides_from_public_search(self):
        p = make_property(self.owner, title="Soon Sold")
        self.login("owner")
        self.client.post(reverse("dealers:listing_action", args=[p.pk]), {"action": "sold"})
        p.refresh_from_db()
        self.assertEqual(p.availability, "sold")
        self.assertNotContains(self.client.get(reverse("properties:list")), "Soon Sold")


class PropertySearchTests(TestCase):
    def setUp(self):
        owner = make_user("o", "owner")
        self.cheap = make_property(owner, title="Cheap Hebbal Flat", price=5000000, city="Bengaluru", bedrooms=2)
        self.rent = make_property(owner, title="Mysuru Villa Rent", price=55000, city="Mysuru", locality="Vijayanagar", listing_type="rent", bedrooms=3, has_parking=True, category="Villas")
        self.big = make_property(owner, title="Pune Big House", price=30000000, city="Pune", bedrooms=5, category="Independent Houses")
        self.office = make_property(owner, title="HITEC Office", price=185000, city="Hyderabad", locality="HITEC City", listing_type="rent", bedrooms=0, category="Office Space")
        make_property(owner, title="Hidden Pending", approval_status="pending", city="Pune")
        make_property(owner, title="Sold One", availability="sold", city="Pune")

    def titles(self, **params):
        resp = self.client.get(reverse("properties:list"), params)
        return {p.title for p in resp.context["page_obj"]}

    def test_filters(self):
        self.assertEqual(self.titles(), {"Cheap Hebbal Flat", "Mysuru Villa Rent", "Pune Big House", "HITEC Office"})  # published AND available only
        self.assertEqual(self.titles(q="mysuru"), {"Mysuru Villa Rent"})
        self.assertEqual(self.titles(q="Vijayanagar"), {"Mysuru Villa Rent"})  # locality search
        self.assertEqual(self.titles(listing_type="rent"), {"Mysuru Villa Rent", "HITEC Office"})
        self.assertEqual(self.titles(max_price=6000000, listing_type="sale"), {"Cheap Hebbal Flat"})
        self.assertEqual(self.titles(min_price=100000, max_price=200000), {"HITEC Office"})
        self.assertEqual(self.titles(bedrooms=4), {"Pune Big House"})
        self.assertEqual(self.titles(parking="on"), {"Mysuru Villa Rent"})

    def test_segment_and_type_filters(self):
        self.assertEqual(self.titles(segment="commercial"), {"HITEC Office"})
        self.assertEqual(self.titles(segment="residential"), {"Cheap Hebbal Flat", "Mysuru Villa Rent", "Pune Big House"})
        self.assertEqual(self.titles(category="villas"), {"Mysuru Villa Rent"})
        self.assertEqual(self.titles(category="office-space"), {"HITEC Office"})

    def test_sold_visible_only_when_explicitly_requested(self):
        self.assertIn("Sold One", self.titles(availability="sold"))

    def test_sorting(self):
        resp = self.client.get(reverse("properties:list"), {"sort": "price_desc"})
        self.assertEqual(resp.context["page_obj"][0].title, "Pune Big House")
        resp = self.client.get(reverse("properties:list"), {"sort": "price_asc"})
        self.assertEqual(resp.context["page_obj"][0].title, "Mysuru Villa Rent")

    def test_invalid_filter_does_not_crash(self):
        self.assertEqual(self.client.get(reverse("properties:list"), {"min_price": "abc", "sort": "zzz", "segment": "x"}).status_code, 200)

    def test_sql_injection_attempt_is_harmless(self):
        before = Property.objects.count()
        resp = self.client.get(reverse("properties:list"), {"q": "'; DROP TABLE properties_property; --"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Property.objects.count(), before)

    def test_pagination(self):
        owner = make_user("o2", "owner")
        for i in range(12):
            make_property(owner, title=f"Bulk {i}")
        self.assertEqual(len(self.client.get(reverse("properties:list")).context["page_obj"]), 9)

    def test_api_lists_only_published_and_available(self):
        resp = self.client.get("/api/properties/")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["count"], 4)  # published AND available only (no pending, no sold)


class FavoriteTests(TestCase):
    def setUp(self):
        self.p = make_property(make_user("o", "owner"))
        make_user("c", "customer")

    def test_anonymous_gets_401(self):
        self.assertEqual(self.client.post(reverse("properties:favorite", args=[self.p.pk])).status_code, 401)

    def test_toggle(self):
        self.client.login(username="c", password="Str0ng!Pass123")
        url = reverse("properties:favorite", args=[self.p.pk])
        self.assertTrue(self.client.post(url).json()["favorited"])
        self.assertEqual(Favorite.objects.count(), 1)
        self.assertFalse(self.client.post(url).json()["favorited"])
        self.assertEqual(Favorite.objects.count(), 0)

    def test_get_not_allowed(self):
        self.client.login(username="c", password="Str0ng!Pass123")
        self.assertEqual(self.client.get(reverse("properties:favorite", args=[self.p.pk])).status_code, 405)

    def test_favorites_page_and_compare(self):
        self.client.login(username="c", password="Str0ng!Pass123")
        self.client.post(reverse("properties:favorite", args=[self.p.pk]))
        self.assertContains(self.client.get(reverse("properties:favorites")), self.p.title)
        self.assertEqual(self.client.get(reverse("properties:compare"), {"ids": [self.p.pk]}).status_code, 200)
