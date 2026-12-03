"""python manage.py setup_marketplace - make sure the default Residential/Commercial property types exist.
(Also runs automatically after every `migrate`; this command exists so you can run it by hand.)"""
from django.core.management.base import BaseCommand

from properties.models import PropertyCategory
from properties.setup import ensure_categories


class Command(BaseCommand):
    help = "Create/repair the default property types (Residential and Commercial)."

    def handle(self, *args, **options):
        created = ensure_categories()
        self.stdout.write(self.style.SUCCESS(f"Created: {', '.join(created) if created else 'nothing new'}"))
        for c in PropertyCategory.objects.order_by("segment", "name"):
            self.stdout.write(f"  [{c.get_segment_display():11}] {c.name:20} rooms={'yes' if c.has_rooms else 'no'}")
