from django.apps import AppConfig
from django.db.models.signals import post_migrate


class PropertiesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "properties"

    def ready(self):
        from .setup import ensure_marketplace_data

        post_migrate.connect(ensure_marketplace_data, sender=self)
