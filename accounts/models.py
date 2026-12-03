from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models

phone_validator = RegexValidator(r"^\+?[0-9]{8,15}$", "Enter a valid phone number (8-15 digits, optional +).")


class User(AbstractUser):
    """Custom user with a role used for role-based access control (RBAC)."""

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        OWNER = "owner", "Dealer"      # stored as role="owner"; shown as "Dealer" everywhere
        CUSTOMER = "customer", "Buyer"

    email = models.EmailField("email address", unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.CUSTOMER, db_index=True)

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def is_admin_role(self):
        return self.role == self.Role.ADMIN

    @property
    def is_owner_role(self):
        return self.role == self.Role.OWNER

    @property
    def is_dealer_role(self):  # alias: the Dealer role is stored as "owner"
        return self.role == self.Role.OWNER

    @property
    def is_customer_role(self):
        return self.role == self.Role.CUSTOMER

    @property
    def display_name(self):
        return self.get_full_name() or self.username


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    phone = models.CharField(max_length=16, blank=True, validators=[phone_validator])
    city = models.CharField(max_length=80, blank=True)
    company_name = models.CharField("business / agency name", max_length=120, blank=True)
    office_address = models.CharField(max_length=300, blank=True)
    bio = models.TextField(max_length=600, blank=True)
    avatar = models.ImageField(upload_to="avatars/", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Profile of {self.user.username}"
