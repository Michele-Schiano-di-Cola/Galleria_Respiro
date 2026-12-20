from datetime import date, datetime, time

from django.core.exceptions import ValidationError

from .models import ExhibitionTranslation

CATEGORIES = {
    "painting", "sculpture", "photography", "drawing", "ceramics",
    "installation", "digital_art", "art_objects", "other",
}
TEXT_FIELDS = ("title", "theme", "description")
LIST_FIELDS = ("artists", "categories", "excluded_dates", "disabled_slots")
DATE_FIELDS = ("start_date", "end_date")
TIME_FIELDS = ("first_opening", "last_closing")
NUMBER_FIELDS = ("slot_minutes", "slot_capacity", "price_cents", "reduced_price_cents", "artwork_count")
EDITABLE = (*LIST_FIELDS, *DATE_FIELDS, *TIME_FIELDS, *NUMBER_FIELDS, "allow_extension")


def parse_date(value):
    day = date.fromisoformat(value)
    if day.isoformat() != value or not 1900 <= day.year <= 9998:
        raise ValueError
    return day


def parse_field(name, value):
    if value is None and name in (*DATE_FIELDS, *TIME_FIELDS, "price_cents", "reduced_price_cents", "artwork_count"):
        return None
    if name in DATE_FIELDS:
        return parse_date(value)
    if name in TIME_FIELDS:
        parsed = time.fromisoformat(value)
        if value != parsed.strftime("%H:%M"):
            raise ValueError
        return parsed
    if name in LIST_FIELDS:
        if not isinstance(value, list) or any(
            not isinstance(item, str) or not item.strip() or len(item) > 200 for item in value
        ):
            raise ValueError
        items = [item.strip() for item in value]
        if len(set(items)) != len(items):
            raise ValueError
        if name == "categories" and set(items) - CATEGORIES:
            raise ValueError
        if name == "excluded_dates":
            for item in items:
                parse_date(item)
        if name == "disabled_slots":
            for item in items:
                if datetime.strptime(item, "%Y-%m-%dT%H:%M").strftime("%Y-%m-%dT%H:%M") != item:
                    raise ValueError
        return items
    if name in NUMBER_FIELDS and type(value) is int and value >= 0:
        if name == "artwork_count" and value == 0:
            raise ValueError
        return value
    if name == "allow_extension" and type(value) is bool:
        return value
    raise ValueError


def apply_fields(show, data):
    if not isinstance(data, dict) or data.keys() - set(EDITABLE) - {"translations"}:
        raise ValidationError("unexpected_fields")
    for name in data.keys() & set(EDITABLE):
        try:
            setattr(show, name, parse_field(name, data[name]))
        except (ValueError, TypeError, OverflowError):
            raise ValidationError({name: "invalid_value"}) from None
    if show.slot_capacity != 30 and "allow_extension" not in data:
        show.allow_extension = False
    show.full_clean()
    translations = {row.language: row for row in show.translations.all()} if show.pk else {}
    changes = data.get("translations", {})
    if not isinstance(changes, dict) or changes.keys() - {"it", "en"}:
        raise ValidationError("invalid_language")
    for language, fields in changes.items():
        if not isinstance(fields, dict) or fields.keys() - set(TEXT_FIELDS):
            raise ValidationError("invalid_translation")
        row = translations.setdefault(language, ExhibitionTranslation(language=language))
        for name, value in fields.items():
            if not isinstance(value, str):
                raise ValidationError("invalid_text")
            setattr(row, name, value.strip())
        row.full_clean(exclude=["exhibition"])
    return translations


def validate_publication(show, translations):
    if not show.artists or not show.categories or not show.artwork_count:
        raise ValidationError("missing_details")
    if show.price_cents is None or show.reduced_price_cents is None:
        raise ValidationError("missing_prices")
    if set(translations) != {"it", "en"} or any(
        not getattr(row, field) for row in translations.values() for field in TEXT_FIELDS
    ):
        raise ValidationError("missing_translations")
    if not show.images.filter(position=0).exists():
        raise ValidationError("missing_cover")
