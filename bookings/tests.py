import datetime

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from bookings.models import Booking
from core.tests_helpers import make_property, make_user


class BookingTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner", "owner")
        self.c1 = make_user("c1", "customer")
        self.c2 = make_user("c2", "customer")
        self.p = make_property(self.owner)
        self.p2 = make_property(self.owner, title="Second")
        self.day = timezone.localdate() + datetime.timedelta(days=3)

    def book(self, user, prop, day=None, slot="11:00"):
        self.client.login(username=user, password="Str0ng!Pass123")
        return self.client.post(reverse("bookings:create", args=[prop.pk]), {"date": (day or self.day).isoformat(), "time_slot": slot, "message": "Hi"})

    def test_successful_booking_notifies_owner(self):
        resp = self.book("c1", self.p)
        self.assertRedirects(resp, reverse("bookings:mine"), fetch_redirect_response=False)
        b = Booking.objects.get()
        self.assertEqual(b.status, "pending")
        self.assertTrue(self.owner.notifications.filter(title="New visit request").exists())

    def test_past_date_rejected(self):
        resp = self.book("c1", self.p, day=timezone.localdate() - datetime.timedelta(days=1))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Booking.objects.count(), 0)

    def test_too_far_ahead_rejected(self):
        resp = self.book("c1", self.p, day=timezone.localdate() + datetime.timedelta(days=90))
        self.assertEqual(Booking.objects.count(), 0)
        self.assertEqual(resp.status_code, 200)

    def test_invalid_slot_rejected(self):
        resp = self.book("c1", self.p, slot="03:33")
        self.assertEqual(Booking.objects.count(), 0)

    def test_duplicate_slot_same_property_rejected(self):
        self.book("c1", self.p)
        resp = self.book("c2", self.p)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Booking.objects.count(), 1)

    def test_owner_cannot_be_double_booked_across_properties(self):
        self.book("c1", self.p)
        self.book("c2", self.p2)
        self.assertEqual(Booking.objects.count(), 1)

    def test_slot_free_again_after_cancellation(self):
        self.book("c1", self.p)
        Booking.objects.update(status="cancelled")
        self.book("c2", self.p)
        self.assertEqual(Booking.objects.filter(status="pending").count(), 1)

    def test_only_customers_can_book(self):
        self.client.login(username="owner", password="Str0ng!Pass123")
        resp = self.client.post(reverse("bookings:create", args=[self.p.pk]), {"date": self.day.isoformat(), "time_slot": "11:00"})
        self.assertEqual(resp.status_code, 403)

    def test_cannot_book_sold_property(self):
        self.p.availability = "sold"; self.p.save()
        self.book("c1", self.p)
        self.assertEqual(Booking.objects.count(), 0)

    def test_owner_confirms_and_customer_notified(self):
        self.book("c1", self.p)
        b = Booking.objects.get()
        self.client.login(username="owner", password="Str0ng!Pass123")
        self.client.post(reverse("bookings:update_status", args=[b.pk]), {"status": "confirmed"})
        b.refresh_from_db()
        self.assertEqual(b.status, "confirmed")
        self.assertTrue(self.c1.notifications.filter(title__icontains="confirmed").exists())

    def test_other_owner_cannot_manage_booking(self):
        self.book("c1", self.p)
        b = Booking.objects.get()
        make_user("rival", "owner")
        self.client.login(username="rival", password="Str0ng!Pass123")
        self.assertEqual(self.client.post(reverse("bookings:update_status", args=[b.pk]), {"status": "confirmed"}).status_code, 403)

    def test_customer_can_cancel_own_but_not_confirm(self):
        self.book("c1", self.p)
        b = Booking.objects.get()
        self.client.post(reverse("bookings:update_status", args=[b.pk]), {"status": "confirmed"})
        b.refresh_from_db()
        self.assertEqual(b.status, "pending")  # customers may not confirm
        self.client.post(reverse("bookings:update_status", args=[b.pk]), {"status": "cancelled"})
        b.refresh_from_db()
        self.assertEqual(b.status, "cancelled")

    def test_other_customer_cannot_cancel(self):
        self.book("c1", self.p)
        b = Booking.objects.get()
        self.client.login(username="c2", password="Str0ng!Pass123")
        self.assertEqual(self.client.post(reverse("bookings:update_status", args=[b.pk]), {"status": "cancelled"}).status_code, 403)

    def test_slots_endpoint(self):
        self.book("c1", self.p)
        resp = self.client.get(reverse("bookings:slots", args=[self.p.pk]), {"date": self.day.isoformat()})
        self.assertIn("11:00", resp.json()["taken"])
        self.assertEqual(self.client.get(reverse("bookings:slots", args=[self.p.pk]), {"date": "garbage"}).status_code, 400)
