from django.conf import settings
from django.core.exceptions import ValidationError
from PIL import Image

ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "webp"}


def validate_image_file(upload):
    """File-upload validation: extension, size and real image content (checked by Pillow)."""
    name = getattr(upload, "name", "")
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise ValidationError("Only JPG, PNG or WEBP images are allowed.")
    max_bytes = settings.MAX_IMAGE_UPLOAD_MB * 1024 * 1024
    if upload.size > max_bytes:
        raise ValidationError(f"Each image must be smaller than {settings.MAX_IMAGE_UPLOAD_MB} MB.")
    try:
        img = Image.open(upload)
        img.verify()
    except Exception:
        raise ValidationError("The uploaded file is not a valid image.")
    finally:
        upload.seek(0)
