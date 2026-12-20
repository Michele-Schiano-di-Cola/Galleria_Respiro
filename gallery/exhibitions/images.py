from io import BytesIO
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from PIL import Image, ImageOps

from .models import Exhibition, ExhibitionImage
from .services import require_staff


def focal_point(values):
    point = {}
    for key in ("focus_x", "focus_y"):
        if key not in values:
            continue
        value = values[key]
        if isinstance(value, str) and value.isascii() and value.isdecimal() and len(value) <= 3:
            value = int(value)
        if type(value) is not int or not 0 <= value <= 100:
            raise ValidationError("invalid_focus")
        point[key] = value
    return point


def normalized_image(upload):
    if not upload or upload.size > 8 * 1024 * 1024:
        raise ValidationError("invalid_image_size")
    try:
        with Image.open(upload, formats=["PNG", "JPEG", "WEBP"]) as original:
            if original.width * original.height > 20000000:
                raise ValidationError("image_too_large")
            original.thumbnail((2400, 2400))
            image = ImageOps.exif_transpose(original).convert("RGB")
            image.info.clear()
            buffer = BytesIO()
            image.save(buffer, format="JPEG", quality=90)
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise ValidationError("invalid_image") from error
    return ContentFile(buffer.getvalue(), name=f"{uuid4().hex}.jpg")


def set_image(actor, pk, position, upload=None, alt_it="", alt_en="", remove=False, focus=None):
    require_staff(actor)
    if not 0 <= position <= 5:
        raise ValidationError("invalid_position")
    content = None if remove else normalized_image(upload)
    with transaction.atomic():
        show = Exhibition.objects.get(pk=pk)
        if show.status == Exhibition.Status.CANCELLED or (
            show.status == Exhibition.Status.PUBLISHED and not show.slots.filter(ends_at__gt=timezone.now(), active=True).exists()
        ):
            raise ValidationError("closed_exhibition")
        if remove and position == 0 and show.status == Exhibition.Status.PUBLISHED:
            raise ValidationError("missing_cover")
        show.images.filter(position=position).delete()
        if not remove:
            photo = ExhibitionImage(
                exhibition=show, position=position, image=content,
                alt_it=alt_it.strip(), alt_en=alt_en.strip(), **focal_point(focus or {}),
            )
            photo.full_clean()
            photo.save()
        show.revision += 1
        show.save(update_fields=["revision"])
