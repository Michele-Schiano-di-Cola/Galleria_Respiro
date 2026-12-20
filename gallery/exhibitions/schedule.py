from datetime import date, datetime, time, timedelta

from dateutil.easter import easter
from django.core.exceptions import ValidationError
from django.utils import timezone

from .models import TimeSlot

COLORS = ("blue", "yellow", "green", "red", "purple", "orange", "white", "black", "pink", "light_blue")
HOLIDAYS = {
    (1, 1), (1, 6), (4, 25), (5, 1), (6, 2), (8, 15),
    (9, 19), (11, 1), (12, 8), (12, 25), (12, 26),
}


def opening_hours(day):
    if day.weekday() == 0 or (day.month, day.day) in HOLIDAYS:
        return None
    if day == easter(day.year) or (day.year >= 2026 and (day.month, day.day) == (10, 4)):
        return None
    return time(10), time(20 if day.weekday() in (4, 5) else 18)


def validate_calendar(show):
    if not show.start_date or not show.end_date:
        raise ValidationError("missing_dates")
    if show.start_date > show.end_date:
        raise ValidationError("invalid_period")
    for day, override in [(show.start_date, show.first_opening), (show.end_date, show.last_closing)]:
        if override and not opening_hours(day):
            raise ValidationError("closed_day_override")


def generate_slots(show):
    validate_calendar(show)
    duration = timedelta(minutes=show.slot_minutes)
    excluded = set(show.excluded_dates)
    disabled = set(show.disabled_slots)
    generated = 0
    for offset in range((show.end_date - show.start_date).days + 1):
        day = show.start_date + timedelta(days=offset)
        hours = opening_hours(day)
        if not hours or day.isoformat() in excluded:
            continue
        opening, closing = hours
        start = show.first_opening if day == show.start_date and show.first_opening else opening
        end = show.last_closing if day == show.end_date and show.last_closing else closing
        if not opening <= start < end <= closing:
            raise ValidationError("outside_opening_hours")
        current = timezone.make_aware(datetime.combine(day, start))
        limit = timezone.make_aware(datetime.combine(day, end))
        if (limit - current) % duration:
            raise ValidationError("incomplete_slot")
        slots = []
        index = 0
        while current < limit:
            if current.strftime("%Y-%m-%dT%H:%M") not in disabled:
                slots.append(TimeSlot(
                    exhibition=show, starts_at=current, ends_at=current + duration,
                    exit_by=current + duration, capacity=show.slot_capacity,
                    letter=chr(65 + index), wristband_color=COLORS[index],
                ))
            index += 1
            current += duration
        if show.allow_extension:
            for slot, following in zip(slots, slots[1:]):
                if slot.ends_at == following.starts_at:
                    slot.exit_by = following.ends_at
        generated += len(slots)
        if generated > 10000:
            raise ValidationError("too_many_slots")
        yield from slots


def archive_cutoff(today):
    try:
        return today.replace(year=today.year - 2)
    except ValueError:
        return date(today.year - 2, 2, 28)
