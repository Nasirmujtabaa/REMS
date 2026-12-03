"""Tests for the image pipeline and the bulk-assignment command."""
import io
import tempfile
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from PIL import Image

from core.tests_helpers import make_property, make_user
from properties.imaging import discover_images, normalize_image, plan_round_robin
from properties.models import PropertyImage
from properties.setup import ensure_categories

MEDIA = tempfile.gettempdir() + "/ef_test_media_cmd"


def write_png(path, size=(80, 60), color="blue"):
    Image.new("RGB", size, color).save(path, "PNG")


class ImagingUnitTests(SimpleTestCase):
    def test_discover_groups_by_prefix_case_insensitive(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("r1.jpg", "r10.png", "r2.webp", "p3.png", "C1.JPG", "c2.png", "notes.txt", "x9.png", "random.png"):
                (Path(d) / name).write_bytes(b"x")
            found = discover_images(d)
            self.assertEqual(sorted(f.name for f in found["residential"]), ["p3.png", "r1.jpg", "r10.png", "r2.webp"])
            self.assertEqual([f.name for f in found["commercial"]], ["C1.JPG", "c2.png"])
            self.assertEqual(sorted(f.name for f in found["skipped"]), ["random.png", "x9.png"])

    def test_numeric_sorting(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("r10.png", "r2.png", "r1.png"):
                (Path(d) / name).write_bytes(b"x")
            self.assertEqual([f.name for f in discover_images(d)["residential"]], ["r1.png", "r2.png", "r10.png"])

    def test_round_robin_is_deterministic_and_wraps(self):
        imgs = [Path("a"), Path("b"), Path("c")]
        plan = plan_round_robin([5, 1, 9, 3], imgs, gallery_count=2)
        self.assertEqual([plan[k][0].name for k in (1, 3, 5, 9)], ["a", "b", "c", "a"])  # ordered by id, wraps
        self.assertEqual([p.name for p in plan[9]], ["a", "b"])
        self.assertEqual(plan_round_robin([1], [], 3), {})

    def test_normalize_gives_3x2_jpeg_for_any_ratio(self):
        for size in ((600, 400), (1000, 300), (300, 900), (500, 500), (3000, 1000)):
            buf = io.BytesIO()
            Image.new("RGB", size, (120, 80, 40)).save(buf, "PNG")
            buf.seek(0)
            out = Image.open(io.BytesIO(normalize_image(buf)))
            self.assertEqual((out.size, out.format), ((1200, 800), "JPEG"), size)


@override_settings(MEDIA_ROOT=MEDIA)
class AssignCommandTests(TestCase):
    def setUp(self):
        ensure_categories()
        self.dealer = make_user("d", "owner")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name in ("p1.png", "r2.png", "c1.png", "C2.png"):
            write_png(Path(self.tmp.name) / name)
        self.res = [make_property(self.dealer, with_image=False, title=f"Res {i}", category="Apartments") for i in range(3)]
        self.com = [make_property(self.dealer, with_image=False, title=f"Com {i}", category="Office Space") for i in range(3)]

    def run_cmd(self, **kw):
        out = io.StringIO()
        call_command("assign_property_images", source=self.tmp.name, gallery_count=kw.pop("gallery_count", 1), stdout=out, **kw)
        return out.getvalue()

    def main_name(self, prop):
        return prop.images.get(is_cover=True).image.name

    def stem(self, prop):
        """'properties/2026/01/ef-00001-p1_AbC123.jpg' -> 'p1' (storage may add a random suffix on collisions)."""
        return Path(self.main_name(prop)).name.split("-")[2].split(".")[0].split("_")[0]

    def test_segment_matching_round_robin_and_report(self):
        text = self.run_cmd()
        # residential pool = p1, r2 ; commercial pool = c1, C2 (by number) - round-robin by property id
        self.assertEqual([self.stem(p) for p in self.res], ["p1", "r2", "p1"])  # third property wraps around (shared image)
        self.assertEqual([self.stem(p) for p in self.com], ["c1", "c2", "c1"])
        self.assertIn("Shared main images", text)
        self.assertTrue(all(p.images.filter(is_cover=True).count() == 1 for p in self.res + self.com))

    def test_second_run_changes_nothing(self):
        self.run_cmd()
        before = PropertyImage.objects.count()
        text = self.run_cmd()
        self.assertEqual(PropertyImage.objects.count(), before)
        self.assertIn("Left untouched", text)

    def test_existing_uploaded_images_are_not_overwritten(self):
        keep = self.res[0]
        PropertyImage.objects.create(property=keep, image=ContentFile(b"GIF89a", name="manual.gif"), is_cover=True)
        self.run_cmd()
        self.assertIn("manual", self.main_name(keep))
        self.assertEqual(keep.images.count(), 1)

    def test_external_url_images_replaced_only_when_asked(self):
        prop = make_property(self.dealer, title="External", category="Apartments")  # has an image_url photo
        self.run_cmd()
        self.assertFalse(prop.images.first().image)  # untouched: still the URL
        self.run_cmd(replace_external=True)
        self.assertTrue(prop.images.get(is_cover=True).image)

    def test_dry_run_saves_nothing(self):
        text = self.run_cmd(dry_run=True)
        self.assertEqual(PropertyImage.objects.count(), 0)
        self.assertIn("Dry run", text)

    def test_property_without_matching_group_is_reported(self):
        for f in Path(self.tmp.name).glob("c*.png"):
            f.unlink()
        for f in Path(self.tmp.name).glob("C*.png"):
            f.unlink()
        text = self.run_cmd()
        self.assertIn("No matching photo group", text)
        self.assertEqual(self.com[0].images.count(), 0)
        self.assertEqual(self.res[0].images.count(), 1)

    def test_gallery_count(self):
        self.run_cmd(gallery_count=2)
        self.assertEqual(self.res[0].images.count(), 2)
