from accounts.models import User

from .models import Notification


def notify(user, title, message="", link="", kind="info"):
    """Create an in-app notification for one user."""
    return Notification.objects.create(user=user, title=title[:140], message=message[:300], link=link[:200], kind=kind)


def notify_admins(title, message="", link="", kind="info"):
    for admin in User.objects.filter(role=User.Role.ADMIN, is_active=True):
        notify(admin, title, message, link, kind)
