"""python manage.py check_db  - shows which database is configured and whether Django can connect."""
from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import connection


class Command(BaseCommand):
    help = "Show the configured database and test the connection."

    def handle(self, *args, **options):
        cfg = settings.DATABASES["default"]
        self.stdout.write(f"DB_ENGINE (from .env): {settings.DB_ENGINE}")
        self.stdout.write(f"Django backend       : {cfg['ENGINE']}")
        if "sqlite" in cfg["ENGINE"]:
            self.stdout.write(f"SQLite file          : {cfg['NAME']}")
        else:
            self.stdout.write(f"Database / user      : {cfg['NAME']} / {cfg['USER']}")
            self.stdout.write(f"Host : port          : {cfg['HOST']} : {cfg['PORT']}")
        try:
            with connection.cursor() as cur:
                cur.execute("SELECT 1")
            self.stdout.write(self.style.SUCCESS("Connection OK."))
        except Exception as exc:
            self.stdout.write(self.style.ERROR(f"Connection FAILED: {exc.__class__.__name__}: {exc}"))
            self.stdout.write(
                "Hints: PostgreSQL service running? database created (CREATE DATABASE estateflow;)? "
                "user/password correct in .env? Or use DB_ENGINE=sqlite for local development."
            )
