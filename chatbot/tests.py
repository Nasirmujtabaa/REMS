import json
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from chatbot.groq_client import GroqUnavailable
from chatbot.retrieval import parse_query
from core.tests_helpers import make_property, make_user


class ParseQueryTests(TestCase):
    def test_budget_bhk_city(self):
        f = parse_query("Show me 2 BHK apartments in Bengaluru under ₹70 lakh", ["Bengaluru", "Mysuru"])
        self.assertEqual(f["bedrooms"], 2)
        self.assertEqual(f["city"], "Bengaluru")
        self.assertEqual(f["max_price"], 7_000_000)
        self.assertEqual(f["category_slug"], "apartments")

    def test_rent_villa(self):
        f = parse_query("I want to rent a villa in Mysuru", ["Mysuru"])
        self.assertEqual((f["listing_type"], f["category_slug"], f["city"]), ("rent", "villas", "Mysuru"))

    def test_crore_and_parking(self):
        f = parse_query("houses below 1.5 crore with parking", [])
        self.assertEqual(f["max_price"], 15_000_000)
        self.assertTrue(f["parking"])


@override_settings(GROQ_API_KEY="")
class ChatbotFallbackTests(TestCase):
    def setUp(self):
        cache.clear()
        owner = make_user("o", "owner")
        self.flat = make_property(owner, title="Hebbal 2BHK", price=6500000, bedrooms=2)
        make_property(owner, title="Pending Flat", approval_status="pending")
        make_property(owner, title="Sold Flat", availability="sold")

    def ask(self, text):
        return self.client.post(reverse("chatbot:message"), data=json.dumps({"message": text}), content_type="application/json")

    def test_fallback_faq_without_api_key(self):
        data = self.ask("How can I schedule a property visit?").json()
        self.assertEqual(data["source"], "fallback")
        self.assertIn("Schedule a visit", data["reply"])

    def test_returns_real_listings_only(self):
        data = self.ask("Show 2 BHK apartments in Bengaluru under 70 lakh").json()
        titles = [p["title"] for p in data["properties"]]
        self.assertEqual(titles, ["Hebbal 2BHK"])  # no pending / sold listings

    def test_no_match_is_stated_clearly(self):
        data = self.ask("Show me villas in Mumbai under 10 lakh").json()
        self.assertEqual(data["properties"], [])
        self.assertIn("couldn't find", data["reply"])

    def test_validation(self):
        self.assertEqual(self.ask("").status_code, 400)
        self.assertEqual(self.ask("x" * 600).status_code, 400)
        bad = self.client.post(reverse("chatbot:message"), data="not json", content_type="application/json")
        self.assertEqual(bad.status_code, 400)

    @override_settings(CHAT_RATE_LIMIT_PER_MIN=3)
    def test_rate_limit(self):
        codes = [self.ask("hello").status_code for _ in range(5)]
        self.assertEqual(codes[:3], [200, 200, 200])
        self.assertEqual(codes[-1], 429)

    def test_get_not_allowed(self):
        self.assertEqual(self.client.get(reverse("chatbot:message")).status_code, 405)


class GroqErrorHandlingTests(TestCase):
    def setUp(self):
        cache.clear()
        make_property(make_user("o", "owner"), title="Hebbal 2BHK")

    @override_settings(GROQ_API_KEY="test-key")
    def test_groq_failure_falls_back(self):
        with mock.patch("chatbot.views.ask_groq", side_effect=GroqUnavailable("http 500")):
            resp = self.client.post(reverse("chatbot:message"), data=json.dumps({"message": "what is built-up area?"}), content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["source"], "fallback")

    @override_settings(GROQ_API_KEY="test-key")
    def test_groq_success_receives_db_context(self):
        with mock.patch("chatbot.views.ask_groq", return_value="Here is one option.") as m:
            resp = self.client.post(reverse("chatbot:message"), data=json.dumps({"message": "show apartments in Bengaluru"}), content_type="application/json")
        self.assertEqual(resp.json()["source"], "ai")
        self.assertIn("Hebbal 2BHK", m.call_args[0][2])  # the context block passed to the model holds the real listing

    def test_groq_http_error_is_wrapped(self):
        from chatbot.groq_client import ask_groq
        fake = mock.Mock(status_code=429)
        with override_settings(GROQ_API_KEY="k"), mock.patch("chatbot.groq_client.requests.post", return_value=fake):
            with self.assertRaises(GroqUnavailable):
                ask_groq([], "hi", "ctx")

    def test_groq_timeout_is_wrapped(self):
        import requests
        from chatbot.groq_client import ask_groq
        with override_settings(GROQ_API_KEY="k"), mock.patch("chatbot.groq_client.requests.post", side_effect=requests.Timeout):
            with self.assertRaises(GroqUnavailable):
                ask_groq([], "hi", "ctx")
