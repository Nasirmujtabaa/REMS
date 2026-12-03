from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import User, UserProfile


@receiver(post_save, sender=User)
def create_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)


@receiver(user_logged_in)
def log_login(sender, request, user, **kwargs):
    from core.utils import log_activity

    log_activity(request, "login", f"{user.username} logged in", user=user)


@receiver(user_logged_out)
def log_logout(sender, request, user, **kwargs):
    from core.utils import log_activity

    if user:
        log_activity(request, "logout", f"{user.username} logged out", user=user)
