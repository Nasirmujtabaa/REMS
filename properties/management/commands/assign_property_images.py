"""Bulk-assign your local photos to properties.

  python manage.py assign_property_images --dry-run            # preview only
  python manage.py assign_property_images                      # properties WITHOUT any image
  python manage.py assign_property_images --replace-external   # also replace seed photos that are only external URLs
  python manage.py assign_property_images --overwrite          # replace every property's images (explicit opt-in)

Files are matched by name: residential = r1, r2, p1, p2 ... ; commercial = c1, c2 ... (any case; jpg/jpeg/png/webp).
Residential photos go ONLY to residential properties, commercial photos ONLY to commercial ones.
Assignment is a deterministic round-robin ordered by property id (no randomness)."""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from properties.imaging import assign_images, discover_images
from properties.models import Property


class Command(BaseCommand):
    help = "Assign residential (r*/p*) and commercial (c*) photos to properties by category."

    def add_arguments(self, parser):
        parser.add_argument("--source", default=str(settings.SEED_IMAGES_DIR), help="Folder containing the photos (default: SEED_IMAGES_DIR)")
        parser.add_argument("--residential-prefixes", default="r,p", help="Comma list of filename prefixes for residential photos (default r,p)")
        parser.add_argument("--commercial-prefixes", default="c", help="Comma list of filename prefixes for commercial photos (default c)")
        parser.add_argument("--gallery-count", type=int, default=3, help="Photos per property: 1 main + (N-1) gallery photos (default 3)")
        parser.add_argument("--replace-external", action="store_true", help="Also replace properties whose images are only external URLs")
        parser.add_argument("--overwrite", action="store_true", help="Replace images of ALL properties (destructive, explicit opt-in)")
        parser.add_argument("--trim-overlays", action="store_true", help="Heuristically cut stray image strips along the bottom of screenshot-sourced photos")
        parser.add_argument("--no-normalize", action="store_true", help="Keep the original files instead of creating consistent 3:2 JPEGs")
        parser.add_argument("--dry-run", action="store_true", help="Show what would happen without saving anything")

    def handle(self, *args, **o):
        source = Path(o["source"])
        if not source.is_dir():
            raise CommandError(f"Image folder not found: {source}\nCreate it and put r1/p1.. and c1.. photos inside, or pass --source.")
        found = discover_images(source, [x.strip() for x in o["residential_prefixes"].split(",") if x.strip()], [x.strip() for x in o["commercial_prefixes"].split(",") if x.strip()])
        self.stdout.write(f"Image folder: {source}")
        self.stdout.write(f"  Residential photos ({len(found['residential'])}): {', '.join(f.name for f in found['residential']) or '-'}")
        self.stdout.write(f"  Commercial photos  ({len(found['commercial'])}): {', '.join(f.name for f in found['commercial']) or '-'}")
        if found["skipped"]:
            self.stdout.write(self.style.WARNING(f"  Ignored (name does not match prefix+number): {', '.join(f.name for f in found['skipped'])}"))
        if not found["residential"] and not found["commercial"]:
            raise CommandError("No matching photos found.")

        props = Property.objects.select_related("category").prefetch_related("images").order_by("pk")
        report = assign_images(
            props, {"residential": found["residential"], "commercial": found["commercial"]}, gallery_count=o["gallery_count"],
            normalize=not o["no_normalize"], trim_overlay=o["trim_overlays"], replace_external=o["replace_external"],
            overwrite=o["overwrite"], dry_run=o["dry_run"],
        )
        verb = "Would assign" if o["dry_run"] else "Assigned"
        self.stdout.write(self.style.SUCCESS(f"\n{verb} images to {len(report['assigned'])} propert{'y' if len(report['assigned']) == 1 else 'ies'}:"))
        for prop, paths in report["assigned"]:
            self.stdout.write(f"  {prop.property_code} [{prop.category.get_segment_display()}] {prop.title[:46]:46} -> main {paths[0].name}; gallery: {', '.join(p.name for p in paths[1:]) or '-'}")
        shared = {name: ps for name, ps in report["shared"].items() if len(ps) > 1}
        if shared:
            self.stdout.write(self.style.WARNING("\nShared main images (more properties than photos - round-robin reuse):"))
            for name, ps in sorted(shared.items()):
                self.stdout.write(f"  {name}: {', '.join(p.property_code for p in ps)}")
        if report["skipped_has_images"]:
            self.stdout.write(f"\nLeft untouched ({len(report['skipped_has_images'])} already have images): " + ", ".join(p.property_code for p in report["skipped_has_images"]))
        if report["no_match"]:
            self.stdout.write(self.style.ERROR(f"\nNo matching photo group for {len(report['no_match'])} propert{'y' if len(report['no_match']) == 1 else 'ies'}: " + ", ".join(f"{p.property_code} ({p.category.get_segment_display()})" for p in report["no_match"])))
        if o["dry_run"]:
            self.stdout.write("\nDry run - nothing was saved.")
