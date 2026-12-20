import json

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from bookings.tickets import COLORS

from . import services
from .forms import apply_fields
from .images import focal_point, normalized_image
from .models import Exhibition, ExhibitionImage
from .schedule import generate_slots


def calendar(fields):
    show = Exhibition()
    apply_fields(show, fields)
    show.disabled_slots = []
    show.excluded_dates = []
    now = timezone.now()
    return [
        {
            "start": slot.starts_at.strftime("%Y-%m-%dT%H:%M"),
            "end": slot.ends_at.strftime("%H:%M"),
            "color": COLORS[slot.wristband_color][1],
            "letter": slot.letter,
            "started": slot.starts_at <= now,
        }
        for slot in generate_slots(show)
    ]


def editor_data(raw):
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValidationError("invalid_json") from None
    keys = {"id", "revision", "action", "changes", "photos", "reason", "confirmation"}
    if not isinstance(data, dict) or data.keys() - keys:
        raise ValidationError("invalid_payload")
    if data.get("action") not in ("draft", "publish", "edit", "cancel"):
        raise ValidationError("invalid_operation")
    if data.get("id") is not None and (type(data["id"]) is not int or not 0 < data["id"] < 2**63):
        raise ValidationError("invalid_payload")
    if not isinstance(data.get("photos", {}), dict):
        raise ValidationError("invalid_payload")
    return data


def prepare_images(photos, files):
    if set(files) - photos.keys():
        raise ValidationError("invalid_position")
    prepared = {}
    for key, meta in photos.items():
        if key not in {"0", "1", "2", "3", "4", "5"}:
            raise ValidationError("invalid_position")
        if meta is None and key not in files:
            prepared[int(key)] = None
            continue
        if not isinstance(meta, dict) or any(
            not isinstance(meta.get(name), str) or not 0 < len(meta[name].strip()) <= 250
            for name in ("alt_it", "alt_en")
        ):
            raise ValidationError("missing_alt")
        prepared[int(key)] = (
            normalized_image(files[key]) if key in files else None,
            {"alt_it": meta["alt_it"].strip(), "alt_en": meta["alt_en"].strip(), **focal_point(meta)},
        )
    return prepared


def update_images(show, prepared, written):
    for position, entry in prepared.items():
        current = show.images.filter(position=position)
        if entry is None:
            if position == 0 and show.status == Exhibition.Status.PUBLISHED:
                raise ValidationError("missing_cover")
            current.delete()
            continue
        upload, metadata = entry
        if upload is None:
            if not current.update(**metadata):
                raise ValidationError("missing_image")
            continue
        current.delete()
        photo = ExhibitionImage(exhibition=show, position=position, **metadata)
        photo.image.save(upload.name, upload, save=False)
        written.append(photo.image)
        photo.full_clean()
        photo.save()


class ReviewChanged(Exception):
    def __init__(self, impact):
        self.impact = impact


def save(actor, data, files):
    services.require_staff(actor)
    action = data["action"]
    changes = data.get("changes", {})
    prepared = prepare_images(data.get("photos", {}), files)
    written = []
    try:
        with transaction.atomic():
            if data.get("id") is None:
                if action not in ("draft", "publish"):
                    raise ValidationError("invalid_operation")
                show = services.create_draft(actor, changes)
                changes = {}
            else:
                show = Exhibition.objects.get(pk=data["id"])
                if show.revision != data.get("revision"):
                    raise ValidationError("stale_revision")
            if show.status == Exhibition.Status.DRAFT:
                if action not in ("draft", "publish"):
                    raise ValidationError("invalid_operation")
            elif action not in ("edit", "cancel") or (action == "cancel" and prepared):
                raise ValidationError("invalid_operation")
            update_images(show, prepared, written)
            if action == "draft" and data.get("id") is None:
                return show
            result, impact = services.change_exhibition(
                actor, show.pk, "edit" if action == "draft" else action, changes,
                data.get("reason", ""), data.get("confirmation"), review_without_reason=True,
            )
            if result is None:
                raise ReviewChanged(impact)
            return result
    except Exception:
        for image in written:
            image.storage.delete(image.name)
        raise
