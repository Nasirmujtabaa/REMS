from django.test import TestCase
from django.urls import reverse

from core.tests_helpers import make_property, make_user


class DashboardTests(TestCase):
    def setUp(self):
        self.admin = make_user("adm", "admin")
        self.owner = make_user("own", "owner")
        self.cust = make_user("cust", "customer")
        make_property(self.owner)

    def test_each_role_dashboard_renders(self):
        for user, name in (("adm", "dashboard:admin"), ("own", "dashboard:owner"), ("cust", "dashboard:customer")):
            self.client.login(username=user, password="Str0ng!Pass123")
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_admin_tables_search_sort_paginate(self):
        self.client.login(username="adm", password="Str0ng!Pass123")
        for name in ("dashboard:users", "dashboard:properties", "dashboard:logs", "dashboard:categories"):
            self.assertEqual(self.client.get(reverse(name), {"q": "x", "sort": "price", "dir": "asc", "page": "99"}).status_code, 200, name)

    def test_csv_export_admin_only(self):
        self.client.login(username="own", password="Str0ng!Pass123")
        self.assertEqual(self.client.get(reverse("dashboard:export", args=["users"])).status_code, 403)
        self.client.login(username="adm", password="Str0ng!Pass123")
        resp = self.client.get(reverse("dashboard:export", args=["properties"]))
        self.assertEqual(resp["Content-Type"], "text/csv")
        self.assertIn("EF-", resp.content.decode())

    def test_admin_cannot_delete_self_but_can_deactivate_others(self):
        self.client.login(username="adm", password="Str0ng!Pass123")
        self.client.post(reverse("dashboard:user_action", args=[self.admin.pk]), {"action": "delete"})
        self.assertTrue(type(self.admin).objects.filter(pk=self.admin.pk).exists())
        self.client.post(reverse("dashboard:user_action", args=[self.cust.pk]), {"action": "toggle"})
        self.cust.refresh_from_db()
        self.assertFalse(self.cust.is_active)

    def test_notifications_flow(self):
        from notifications.utils import notify
        n = notify(self.cust, "Hello", "World", "/properties/")
        self.client.login(username="cust", password="Str0ng!Pass123")
        self.assertEqual(self.client.get(reverse("notifications:count")).json()["count"], 1)
        # another user cannot mark it read
        self.client.login(username="own", password="Str0ng!Pass123")
        self.assertEqual(self.client.post(reverse("notifications:read", args=[n.pk])).status_code, 404)
        self.client.login(username="cust", password="Str0ng!Pass123")
        self.assertRedirects(self.client.post(reverse("notifications:read", args=[n.pk])), "/properties/", fetch_redirect_response=False)
        self.assertEqual(self.client.get(reverse("notifications:count")).json()["count"], 0)

    def test_custom_404(self):
        resp = self.client.get("/definitely/not/here/")
        self.assertEqual(resp.status_code, 404)
