from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from core.tests_helpers import make_user


class AuthTests(TestCase):
    def test_registration_creates_customer_and_logs_in(self):
        resp = self.client.post(reverse("accounts:register"), {
            "username": "newbie", "first_name": "New", "last_name": "User", "email": "newbie@test.example",
            "role": "customer", "phone": "+919812345678", "password1": "Str0ng!Pass123", "password2": "Str0ng!Pass123"})
        self.assertRedirects(resp, reverse("dashboard:home"), fetch_redirect_response=False)
        user = User.objects.get(username="newbie")
        self.assertEqual(user.role, "customer")
        self.assertEqual(user.profile.phone, "+919812345678")
        self.assertTrue(user.check_password("Str0ng!Pass123"))  # stored hashed, not plain text
        self.assertNotEqual(user.password, "Str0ng!Pass123")

    def test_cannot_self_register_as_admin(self):
        """The buyer form has no role field: extra role/is_superuser POST values are ignored."""
        self.client.post(reverse("accounts:register"), {
            "username": "sneaky", "email": "s@test.example", "role": "admin", "is_superuser": "on", "is_staff": "on",
            "password1": "Str0ng!Pass123", "password2": "Str0ng!Pass123"})
        user = User.objects.get(username="sneaky")
        self.assertEqual(user.role, "customer")
        self.assertFalse(user.is_superuser or user.is_staff)

    def test_buyer_registration_cannot_create_dealer(self):
        self.client.post(reverse("accounts:register"), {"username": "b2", "email": "b2@test.example", "role": "owner",
                                                        "password1": "Str0ng!Pass123", "password2": "Str0ng!Pass123"})
        self.assertEqual(User.objects.get(username="b2").role, "customer")

    def test_weak_password_rejected(self):
        resp = self.client.post(reverse("accounts:register"), {
            "username": "weak", "email": "w@test.example", "role": "customer", "password1": "12345678", "password2": "12345678"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(username="weak").exists())

    def test_duplicate_email_rejected(self):
        make_user("first")
        resp = self.client.post(reverse("accounts:register"), {
            "username": "second", "email": "first@test.example", "role": "customer",
            "password1": "Str0ng!Pass123", "password2": "Str0ng!Pass123"})
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(User.objects.filter(username="second").exists())

    def test_login_with_username_and_email(self):
        make_user("alice")
        self.assertTrue(self.client.login(username="alice", password="Str0ng!Pass123"))
        self.client.logout()
        resp = self.client.post(reverse("accounts:login"), {"username": "alice@test.example", "password": "Str0ng!Pass123"})
        self.assertRedirects(resp, reverse("dashboard:home"), fetch_redirect_response=False)

    def test_login_wrong_password(self):
        make_user("bob")
        resp = self.client.post(reverse("accounts:login"), {"username": "bob", "password": "nope"})
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        make_user("carol")
        self.client.login(username="carol", password="Str0ng!Pass123")
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)


class RoleAccessTests(TestCase):
    def setUp(self):
        self.customer = make_user("cust", "customer")
        self.owner = make_user("own", "owner")
        self.admin = make_user("adm", "admin")

    def test_anonymous_redirected_to_login(self):
        for name in ("dashboard:home", "properties:create", "dashboard:admin", "bookings:mine"):
            resp = self.client.get(reverse(name))
            self.assertEqual(resp.status_code, 302, name)
            self.assertIn(reverse("accounts:login"), resp.url)

    def test_customer_forbidden_from_owner_and_admin_areas(self):
        self.client.login(username="cust", password="Str0ng!Pass123")
        for name in ("properties:create", "properties:mine", "dashboard:admin", "dashboard:owner", "dashboard:users", "bookings:manage"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_owner_forbidden_from_admin_area(self):
        self.client.login(username="own", password="Str0ng!Pass123")
        self.assertEqual(self.client.get(reverse("dashboard:admin")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:users")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:owner")).status_code, 200)

    def test_admin_access_and_dashboard_redirect(self):
        self.client.login(username="adm", password="Str0ng!Pass123")
        self.assertEqual(self.client.get(reverse("dashboard:admin")).status_code, 200)
        self.assertRedirects(self.client.get(reverse("dashboard:home")), reverse("dashboard:admin"), fetch_redirect_response=False)

    def test_superuser_gets_admin_role(self):
        su = User.objects.create_superuser("root", "root@test.example", "Str0ng!Pass123")
        self.assertEqual(su.role, "admin")
