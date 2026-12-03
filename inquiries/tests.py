from django.test import TestCase
from django.urls import reverse

from core.models import ContactMessage
from core.tests_helpers import make_property, make_user
from inquiries.models import Inquiry


class InquiryTests(TestCase):
    def setUp(self):
        self.owner = make_user("owner", "owner")
        self.cust = make_user("cust", "customer")
        self.p = make_property(self.owner)

    def send(self, message="I would like to know more about this flat."):
        self.client.login(username="cust", password="Str0ng!Pass123")
        return self.client.post(reverse("inquiries:create", args=[self.p.pk]), {"kind": "buy", "phone": "", "message": message})

    def test_submit_inquiry_notifies_owner(self):
        self.assertRedirects(self.send(), reverse("inquiries:mine"), fetch_redirect_response=False)
        i = Inquiry.objects.get()
        self.assertEqual(i.status, "new")
        self.assertTrue(self.owner.notifications.filter(title="New inquiry").exists())

    def test_short_message_rejected(self):
        resp = self.send("hi")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(Inquiry.objects.count(), 0)

    def test_anonymous_must_login(self):
        resp = self.client.post(reverse("inquiries:create", args=[self.p.pk]), {"kind": "buy", "message": "Long enough message here"})
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Inquiry.objects.count(), 0)

    def test_owner_responds_and_customer_sees_status(self):
        self.send()
        i = Inquiry.objects.get()
        self.client.login(username="owner", password="Str0ng!Pass123")
        self.client.post(reverse("inquiries:respond", args=[i.pk]), {"status": "contacted", "response": "Call me anytime."})
        i.refresh_from_db()
        self.assertEqual((i.status, i.response), ("contacted", "Call me anytime."))
        self.assertIsNotNone(i.responded_at)
        self.client.login(username="cust", password="Str0ng!Pass123")
        self.assertContains(self.client.get(reverse("inquiries:mine")), "Call me anytime.")

    def test_other_owner_cannot_respond(self):
        self.send()
        i = Inquiry.objects.get()
        make_user("rival", "owner")
        self.client.login(username="rival", password="Str0ng!Pass123")
        self.assertEqual(self.client.post(reverse("inquiries:respond", args=[i.pk]), {"status": "resolved", "response": "x"}).status_code, 403)

    def test_contact_form_stores_message(self):
        resp = self.client.post(reverse("core:contact"), {"name": "Guest", "email": "g@test.example", "subject": "Hello", "message": "Testing the contact form."})
        self.assertRedirects(resp, reverse("core:contact"), fetch_redirect_response=False)
        self.assertEqual(ContactMessage.objects.count(), 1)
