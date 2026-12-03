"""End-to-end tests of the dealer portal and its connection to the buyer website."""
import datetime
import tempfile

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking
from core.tests_helpers import image_file, make_property, make_user
from inquiries.models import Inquiry
from properties.models import Property, PropertyCategory, PropertyReport
from properties.setup import ensure_categories

MEDIA = tempfile.gettempdir() + "/ef_test_media"
PW = "Str0ng!Pass123"
REGISTER = {"full_name": "Ravi Kumar", "email": "ravi@dealer.example", "phone": "+919812345678", "password1": PW, "password2": PW,
            "business_name": "Kumar Realty", "office_address": "MG Road, Vijayapura"}


def listing_payload(category_slug="apartments", **extra):
    cat = PropertyCategory.objects.get(slug=category_slug)
    data = {"title": "Dealer Flat", "description": "Bright flat.", "segment": cat.segment, "category": cat.pk, "listing_type": "sale",
            "price": 4500000, "city": "Vijayapura", "locality": "Athani Road", "location": "Athani Road", "address": "", "state": "Karnataka",
            "postal_code": "586103", "bedrooms": 2, "bathrooms": 2, "balconies": 1, "area_value": 1200, "area_unit": "sqft",
            "furnishing": "semi", "availability": "available", "intent": "submit"}
    data.update(extra)
    return data


class DealerAccountTests(TestCase):
    def setUp(self):
        ensure_categories()

    def test_for_dealers_link_is_in_navbar(self):
        html = self.client.get(reverse("core:home")).content.decode()
        self.assertIn("For Dealers", html)
        self.assertIn(reverse("dealers:landing"), html)
        self.assertEqual(self.client.get(reverse("dealers:landing")).status_code, 200)

    def test_dealer_registration(self):
        resp = self.client.post(reverse("dealers:register"), REGISTER)
        self.assertRedirects(resp, reverse("dealers:dashboard"), fetch_redirect_response=False)
        user = User.objects.get(email="ravi@dealer.example")
        self.assertEqual((user.role, user.first_name, user.last_name), ("owner", "Ravi", "Kumar"))
        self.assertFalse(user.is_staff or user.is_superuser)
        self.assertEqual((user.profile.phone, user.profile.company_name, user.profile.office_address), ("+919812345678", "Kumar Realty", "MG Road, Vijayapura"))
        self.assertTrue(user.check_password(PW))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_dealer_registration_cannot_request_admin(self):
        self.client.post(reverse("dealers:register"), {**REGISTER, "role": "admin", "is_superuser": "on", "is_staff": "on"})
        user = User.objects.get(email="ravi@dealer.example")
        self.assertEqual(user.role, "owner")
        self.assertFalse(user.is_superuser or user.is_staff)

    def test_dealer_registration_validation(self):
        make_user("existing", "owner")
        for bad in ({"password2": "different"}, {"password1": "12345678", "password2": "12345678"}, {"email": "existing@test.example"}, {"phone": "abc"}, {"full_name": ""}):
            resp = self.client.post(reverse("dealers:register"), {**REGISTER, **bad})
            self.assertEqual(resp.status_code, 200, bad)
        self.assertFalse(User.objects.filter(email="ravi@dealer.example").exists())

    def test_dealer_login_goes_to_dashboard(self):
        self.client.post(reverse("dealers:register"), REGISTER)
        self.client.post(reverse("accounts:logout"))
        resp = self.client.post(reverse("dealers:login"), {"username": "ravi@dealer.example", "password": PW})
        self.assertRedirects(resp, reverse("dealers:dashboard"), fetch_redirect_response=False)

    def test_buyer_cannot_use_dealer_login(self):
        make_user("buyer", "customer")
        resp = self.client.post(reverse("dealers:login"), {"username": "buyer", "password": PW})
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_dealer_logging_in_through_main_login_lands_on_dealer_dashboard(self):
        make_user("deal", "owner")
        resp = self.client.post(reverse("accounts:login"), {"username": "deal", "password": PW}, follow=True)
        self.assertEqual(resp.redirect_chain[-1][0], reverse("dealers:dashboard"))

    def test_dealer_pages_require_login(self):
        for name in ("dealers:dashboard", "dealers:properties", "dealers:property_add", "dealers:enquiries", "dealers:visits"):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302, name)
            self.assertIn("/accounts/login/", resp.url)


class DealerDashboardTests(TestCase):
    def test_statistics_come_from_database(self):
        dealer, other, buyer = make_user("d", "owner"), make_user("d2", "owner"), make_user("b", "customer")
        make_property(dealer, title="Active")
        make_property(dealer, title="Pending", approval_status="pending")
        make_property(dealer, title="Sold", availability="sold")
        make_property(dealer, title="Rented", availability="rented", listing_type="rent")
        foreign = make_property(other, title="Foreign")
        mine = Property.objects.get(title="Active")
        Inquiry.objects.create(property=mine, customer=buyer, message="Is it available?")
        Inquiry.objects.create(property=foreign, customer=buyer, message="Not for me")
        Booking.objects.create(property=mine, customer=buyer, date=timezone.localdate() + datetime.timedelta(days=2), time_slot="11:00")
        self.client.login(username="d", password=PW)
        resp = self.client.get(reverse("dealers:dashboard"))
        stats = {label: value for label, value, _icon in resp.context["stats"]}
        self.assertEqual(stats["Total properties"], 4)
        self.assertEqual(stats["Active listings"], 1)
        self.assertEqual(stats["Pending approval"], 1)
        self.assertEqual(stats["Sold"], 1)
        self.assertEqual(stats["Rented"], 1)
        self.assertEqual(stats["Buyer enquiries"], 1)  # only THIS dealer's
        self.assertEqual(stats["Pending viewing requests"], 1)


@override_settings(MEDIA_ROOT=MEDIA)
class DealerToBuyerWorkflowTests(TestCase):
    def setUp(self):
        ensure_categories()
        self.dealer = make_user("dealer", "owner")
        self.buyer = make_user("buyer", "customer")
        self.admin = make_user("boss", "admin")

    def login(self, name):
        self.client.login(username=name, password=PW)

    def add(self, **extra):
        files = {"main_image": image_file("main.png"), "images": [image_file("g1.png"), image_file("g2.png")]}
        return self.client.post(reverse("dealers:property_add"), {**listing_payload(**extra), **files})

    @override_settings(LISTINGS_REQUIRE_APPROVAL=False)
    def test_property_added_by_dealer_appears_for_buyers(self):
        self.login("dealer")
        self.add(title="Visible Immediately")
        prop = Property.objects.get(title="Visible Immediately")
        self.assertEqual((prop.owner, prop.approval_status), (self.dealer, "approved"))
        self.assertEqual(prop.images.count(), 3)  # main + 2 gallery photos stored in the database
        self.assertEqual(prop.images.filter(is_cover=True).count(), 1)
        self.client.logout()
        # buyer-facing pages read from the same database rows
        for url in (reverse("properties:list"), reverse("properties:list") + "?listing_type=sale", reverse("properties:list") + "?segment=residential", reverse("core:home")):
            self.assertContains(self.client.get(url), "Visible Immediately")
        self.assertNotContains(self.client.get(reverse("properties:list") + "?listing_type=rent"), "Visible Immediately")
        detail = self.client.get(reverse("properties:detail", args=[prop.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(len(detail.context["gallery"]), 3)
        self.assertEqual(detail.context["p"].owner, self.dealer)

    @override_settings(LISTINGS_REQUIRE_APPROVAL=True)
    def test_approval_workflow(self):
        self.login("dealer")
        self.add(title="Needs Approval")
        prop = Property.objects.get(title="Needs Approval")
        self.assertEqual(prop.approval_status, "pending")
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("properties:list")), "Needs Approval")
        self.login("boss")
        self.client.post(reverse("properties:moderate", args=[prop.pk]), {"action": "approve"})
        self.client.logout()
        self.assertContains(self.client.get(reverse("properties:list")), "Needs Approval")

    def test_commercial_listing_shows_under_commercial_filter_only(self):
        self.login("dealer")
        self.add(title="Dealer Office", **{**listing_payload("office-space"), "title": "Dealer Office", "bedrooms": "", "balconies": ""})
        prop = Property.objects.get(title="Dealer Office")
        self.assertEqual(prop.category.segment, "commercial")
        Property.objects.filter(pk=prop.pk).update(approval_status="approved")
        def titles(**query):
            return {p.title for p in self.client.get(reverse("properties:list"), query).context["page_obj"]}

        self.assertIn("Dealer Office", titles(segment="commercial"))
        self.assertNotIn("Dealer Office", titles(segment="residential"))

    def test_buyer_enquiry_reaches_dealer_and_dealer_can_reply(self):
        prop = make_property(self.dealer, title="Enquire Here")
        self.login("buyer")
        resp = self.client.post(reverse("inquiries:create", args=[prop.pk]), {"kind": "buy", "phone": "", "message": "Is the price negotiable?"})
        self.assertRedirects(resp, reverse("inquiries:mine"), fetch_redirect_response=False)
        inquiry = Inquiry.objects.get()
        self.assertEqual((inquiry.customer, inquiry.property.owner), (self.buyer, self.dealer))  # buyer + property + dealer linked
        self.client.logout()
        self.login("dealer")
        self.assertContains(self.client.get(reverse("dealers:enquiries")), "Is the price negotiable?")
        self.client.post(reverse("inquiries:respond", args=[inquiry.pk]), {"status": "contacted", "response": "Yes, a little."})
        self.client.logout()
        self.login("buyer")
        self.assertContains(self.client.get(reverse("inquiries:mine")), "Yes, a little.")

    def test_viewing_request_reaches_dealer(self):
        prop = make_property(self.dealer, title="View Me")
        self.login("buyer")
        day = (timezone.localdate() + datetime.timedelta(days=3)).isoformat()
        self.client.post(reverse("bookings:create", args=[prop.pk]), {"date": day, "time_slot": "11:00", "message": "Morning please"})
        self.assertEqual(Booking.objects.get().property.owner, self.dealer)
        self.client.logout()
        self.login("dealer")
        self.assertContains(self.client.get(reverse("dealers:visits")), "View Me")

    def test_dealer_cannot_touch_another_dealers_property(self):
        make_user("rival", "owner")
        prop = make_property(self.dealer, title="Target Property")
        self.login("rival")
        for method, name in (("get", "dealers:property_detail"), ("get", "dealers:property_edit"), ("post", "dealers:property_edit"),
                             ("post", "dealers:property_delete"), ("post", "dealers:listing_action")):
            resp = getattr(self.client, method)(reverse(name, args=[prop.pk]), {**listing_payload(), "action": "sold"} if method == "post" else {})
            self.assertEqual(resp.status_code, 403, name)
        prop.refresh_from_db()
        self.assertEqual((prop.title, prop.availability), ("Target Property", "available"))
        self.assertNotContains(self.client.get(reverse("dealers:properties")), "Target Property")  # not even listed for the rival

    def test_buyer_cannot_access_dealer_crud(self):
        prop = make_property(self.dealer)
        self.login("buyer")
        for name, args in (("dealers:dashboard", []), ("dealers:properties", []), ("dealers:property_add", []), ("dealers:property_edit", [prop.pk]),
                           ("dealers:property_detail", [prop.pk]), ("dealers:enquiries", []), ("dealers:visits", [])):
            self.assertEqual(self.client.get(reverse(name, args=args)).status_code, 403, name)
        self.assertEqual(self.client.post(reverse("dealers:property_add"), listing_payload()).status_code, 403)
        self.assertEqual(self.client.post(reverse("dealers:property_delete", args=[prop.pk])).status_code, 403)
        self.assertTrue(Property.objects.filter(pk=prop.pk).exists())

    def test_publish_requires_photo(self):
        prop = make_property(self.dealer, approval_status="draft", with_image=False)
        self.login("dealer")
        self.client.post(reverse("dealers:listing_action", args=[prop.pk]), {"action": "submit"})
        prop.refresh_from_db()
        self.assertEqual(prop.approval_status, "draft")  # still a draft: no photo

    @override_settings(LISTINGS_REQUIRE_APPROVAL=True)
    def test_draft_can_be_submitted_once_it_has_a_photo(self):
        prop = make_property(self.dealer, approval_status="draft")
        self.login("dealer")
        self.client.post(reverse("dealers:listing_action", args=[prop.pk]), {"action": "submit"})
        prop.refresh_from_db()
        self.assertEqual(prop.approval_status, "pending")

    def test_missing_or_broken_images_do_not_break_pages(self):
        with_url = make_property(self.dealer, title="Broken URL")
        none = make_property(self.dealer, title="No Image", with_image=False)
        for prop in (with_url, none):
            self.assertEqual(self.client.get(reverse("properties:detail", args=[prop.pk])).status_code, 200)
        html = self.client.get(reverse("properties:list")).content.decode()
        self.assertIn("placeholder.svg", html)  # fallback present in onerror handler / for imageless listing

    def test_public_dealer_profile_lists_only_available(self):
        make_property(self.dealer, title="On Profile")
        make_property(self.dealer, title="Hidden Draft", approval_status="draft")
        make_property(self.dealer, title="Gone", availability="sold")
        html = self.client.get(reverse("dealers:profile", args=[self.dealer.pk])).content.decode()
        self.assertIn("On Profile", html)
        self.assertNotIn("Hidden Draft", html)
        self.assertNotIn("Gone", html)

    def test_report_listing(self):
        prop = make_property(self.dealer)
        self.login("buyer")
        url = reverse("properties:report", args=[prop.pk])
        self.client.post(url, {"reason": "fraud", "details": "Looks fake"})
        self.client.post(url, {"reason": "fraud"})  # duplicate while open
        self.assertEqual(PropertyReport.objects.count(), 1)
        self.client.logout()
        self.login("dealer")
        self.client.post(url, {"reason": "other"})  # dealers cannot report their own listing
        self.assertEqual(PropertyReport.objects.count(), 1)

    def test_chatbot_recommends_only_published_available_dealer_listings(self):
        import json
        from django.core.cache import cache
        cache.clear()
        make_property(self.dealer, title="Chat Visible", city="Vijayapura")
        make_property(self.dealer, title="Chat Draft", city="Vijayapura", approval_status="draft")
        with override_settings(GROQ_API_KEY=""):
            resp = self.client.post(reverse("chatbot:message"), data=json.dumps({"message": "show apartments in Vijayapura"}), content_type="application/json")
        self.assertEqual([p["title"] for p in resp.json()["properties"]], ["Chat Visible"])
