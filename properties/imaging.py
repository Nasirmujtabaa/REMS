"""Image helpers: normalising photos for consistent cards, and bulk assignment of local images to properties.

Everything that needs only Pillow lives at the top; Django-specific pieces are imported inside functions so the
pure image code can be tested without a Django environment."""
import io
import re
from pathlib import Path

from PIL import Image, ImageChops, ImageEnhance, ImageFilter, ImageOps, ImageStat

TARGET_SIZE = (1200, 800)  # 3:2 - the aspect ratio used by property cards and the gallery
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


# ------------------------------------------------------------------ pure Pillow code
def _to_rgb(img):
    img = ImageOps.exif_transpose(img)
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, mask=rgba.split()[-1])
        return bg
    return img.convert("RGB")


def _small(img, width=1000):
    """Copy used for fast analysis. Nearest-neighbour keeps hard edges hard (smoothing would hide overlay edges)."""
    if img.width <= width:
        return img
    return img.resize((width, max(1, int(img.height * width / img.width))), Image.NEAREST)


def _strip_stats(img, box):
    st = ImageStat.Stat(img.crop(box).convert("L"))
    return st.mean[0], st.stddev[0]


def trim_uniform_borders(img, dark=22, max_ratio=0.12):
    """Remove thin near-black / near-white borders (typical screenshot artefacts). Conservative: at most 12% per side."""
    small = _small(img)
    sw, sh = small.size
    sx, sy = img.width / sw, img.height / sh

    def uniform(box):
        mean, std = _strip_stats(small, box)
        return std < 4 and (mean < dark or mean > 250)

    top = 0
    while top < sh * max_ratio and uniform((0, top, sw, top + 1)):
        top += 1
    bottom = sh
    while sh - bottom < sh * max_ratio and uniform((0, bottom - 1, sw, bottom)):
        bottom -= 1
    left = 0
    while left < sw * max_ratio and uniform((left, 0, left + 1, sh)):
        left += 1
    right = sw
    while sw - right < sw * max_ratio and uniform((right - 1, 0, right, sh)):
        right -= 1
    if (top, bottom, left, right) == (0, sh, 0, sw):
        return img
    return img.crop((int(left * sx), int(top * sy), int(right * sx), int(bottom * sy)))


def find_bottom_overlay_row(img, min_jump=45.0, min_ratio=3.0):
    """Heuristic: some screenshot-sourced pictures have a stray strip of another picture along the bottom.
    Returns the (full-resolution) row where that strip starts, or None. Only a very sharp, full-width edge in the
    lower part of the picture triggers it. Used only when explicitly requested (--trim-overlays)."""
    small = _small(img.convert("RGB"))
    w, h = small.size
    if h < 60:
        return None
    jumps = []
    for r in range(1, h):
        diff = ImageChops.difference(small.crop((0, r - 1, w, r)), small.crop((0, r, w, r + 1)))
        jumps.append(sum(ImageStat.Stat(diff).mean) / 3.0)  # jumps[r-1] = change between row r-1 and r
    lo, hi = int(h * 0.55), int(h * 0.92)
    window = jumps[lo:hi]
    if not window:
        return None
    peak = max(window)
    idx = lo + window.index(peak)
    base = sorted(jumps[:lo])
    median = base[len(base) // 2] or 1.0
    if peak >= min_jump and peak / median >= min_ratio:
        return int((idx + 1) * img.height / h)
    return None


def normalize_image(source, size=TARGET_SIZE, trim_overlay=False, quality=88):
    """Return JPEG bytes sized to a 3:2 canvas without distortion.
    * ratio 1.2-2.6  -> centred cover crop (fills the card edge to edge)
    * extreme panoramas / portrait / square -> whole picture kept, centred over a blurred copy of itself."""
    img = Image.open(source)
    img.load()
    img = _to_rgb(img)
    img = trim_uniform_borders(img)
    if trim_overlay:
        row = find_bottom_overlay_row(img)
        if row:
            img = img.crop((0, 0, img.width, row))
    w, h = img.size
    ratio = w / h
    if 1.2 <= ratio <= 2.6:
        out = ImageOps.fit(img, size, method=Image.LANCZOS, centering=(0.5, 0.5))
    else:
        bg = ImageOps.fit(img, size, method=Image.LANCZOS).filter(ImageFilter.GaussianBlur(26))
        bg = ImageEnhance.Brightness(bg).enhance(0.82)
        fg = ImageOps.contain(img, size, method=Image.LANCZOS)
        bg.paste(fg, ((size[0] - fg.width) // 2, (size[1] - fg.height) // 2))
        out = bg
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
    return buf.getvalue()


# ------------------------------------------------------------------ discovery & planning (pure Python)
_NAME_RE = re.compile(r"^([a-z]+)[\s_\-]*(\d+)$")


def discover_images(source, residential_prefixes=("r", "p"), commercial_prefixes=("c",)):
    """Scan `source` (top level only) for files such as r1.jpg, p2.png, C3.JPG and group them by prefix.
    Returns {"residential": [Path...], "commercial": [Path...], "skipped": [Path...]} - numerically sorted."""
    result = {"residential": [], "commercial": [], "skipped": []}
    src = Path(source)
    if not src.is_dir():
        return result
    res_p = {p.lower() for p in residential_prefixes}
    com_p = {p.lower() for p in commercial_prefixes}
    found = {"residential": [], "commercial": []}
    for f in src.iterdir():
        if not f.is_file() or f.suffix.lower() not in IMAGE_EXTS:
            continue
        m = _NAME_RE.match(f.stem.lower())
        if not m:
            result["skipped"].append(f)
            continue
        prefix, num = m.group(1), int(m.group(2))
        if prefix in res_p:
            found["residential"].append((num, f))
        elif prefix in com_p:
            found["commercial"].append((num, f))
        else:
            result["skipped"].append(f)
    for key in found:
        result[key] = [f for _, f in sorted(found[key], key=lambda t: (t[0], t[1].name.lower()))]
    result["skipped"].sort(key=lambda p: p.name.lower())
    return result


def plan_round_robin(property_ids, images, gallery_count=3):
    """Deterministic round-robin: the k-th property (ordered by id) gets images k, k+1, k+2 ... (mod N).
    Returns {property_id: [Path, ...]}; the first path is the main image."""
    plan = {}
    n = len(images)
    if not n:
        return plan
    count = max(1, min(gallery_count, n))
    for k, pid in enumerate(sorted(property_ids)):
        plan[pid] = [images[(k + j) % n] for j in range(count)]
    return plan


# ------------------------------------------------------------------ Django-aware helpers
def normalized_content_file(fileobj, name_hint="photo", trim_overlay=False):
    """Normalise an uploaded/opened image and wrap it in a Django ContentFile (JPEG)."""
    from uuid import uuid4

    from django.core.files.base import ContentFile

    data = normalize_image(fileobj, trim_overlay=trim_overlay)
    stem = re.sub(r"[^a-z0-9]+", "-", str(name_hint).lower()).strip("-")[:40] or "photo"
    return ContentFile(data, name=f"{stem}-{uuid4().hex[:8]}.jpg")


def assign_images(properties, images_by_segment, gallery_count=3, normalize=True, trim_overlay=False,
                  replace_external=False, overwrite=False, dry_run=False):
    """Assign local images to properties by segment (residential <- r*/p*, commercial <- c*).

    * default: only properties that have NO image get one
    * replace_external: properties whose images are all external URLs are also (re)assigned
    * overwrite: every property is re-assigned (explicit opt-in)
    Returns a report dict; never touches properties that already have uploaded images unless overwrite=True."""
    from django.core.files.base import ContentFile

    from .models import PropertyImage

    report = {"assigned": [], "skipped_has_images": [], "no_match": [], "shared": {}}
    eligible = {"residential": [], "commercial": []}
    for p in properties:
        imgs = list(p.images.all())
        has_uploaded = any(i.image for i in imgs)
        has_any = bool(imgs)
        if overwrite or not has_any or (replace_external and has_any and not has_uploaded):
            eligible[p.category.segment].append(p)
        else:
            report["skipped_has_images"].append(p)
    for segment, props in eligible.items():
        pool = images_by_segment.get(segment, [])
        if not pool:
            report["no_match"].extend(props)
            continue
        plan = plan_round_robin([p.pk for p in props], pool, gallery_count)
        by_pk = {p.pk: p for p in props}
        for pid, paths in plan.items():
            prop = by_pk[pid]
            report["assigned"].append((prop, paths))
            report["shared"].setdefault(paths[0].name, []).append(prop)
            if dry_run:
                continue
            for img in prop.images.all():
                if img.image:
                    img.image.delete(save=False)
                img.delete()
            for order, path in enumerate(paths):
                data = normalize_image(path, trim_overlay=trim_overlay) if normalize else path.read_bytes()
                ext = ".jpg" if normalize else path.suffix.lower()
                PropertyImage.objects.create(
                    property=prop, is_cover=(order == 0), order=order, caption=f"{prop.title} - photo {order + 1}",
                    image=ContentFile(data, name=f"{prop.property_code.lower()}-{path.stem.lower()}{ext}"),
                )
    return report
