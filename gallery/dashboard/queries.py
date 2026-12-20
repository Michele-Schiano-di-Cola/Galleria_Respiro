from collections import Counter
from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.db.models import F, Q, Sum
from django.urls import reverse
from django.utils import timezone

from bookings.models import Booking, Movement
from bookings.tickets import COLORS, wristband
from exhibitions.models import Exhibition, TimeSlot


def titles(language):
    return dict(Exhibition.objects.exclude(status="draft").filter(
        translations__language=language
    ).order_by("-start_date", "-pk").values_list("pk", "translations__title"))


def midnight(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def period(params, today):
    preset = params.get("period", "all")
    if preset == "all":
        return None, None
    if preset in ("today", "7", "30", "month", "year"):
        days = {"today": 1, "7": 7, "30": 30, "month": today.day, "year": today.timetuple().tm_yday}
        return today - timedelta(days=days[preset] - 1), today
    if preset == "custom":
        try:
            start = date.fromisoformat(params.get("start", ""))
            end = date.fromisoformat(params.get("end", ""))
            if start <= end and start.year >= 1900 and end.year < 9999:
                return start, end
        except ValueError:
            pass
    raise ValidationError("invalid_period")


def ratio(a, b, scale=100):
    return round(scale * a / b, 2) if b else None


def entries_by_slot():
    return Movement.objects.values("booking__slot_id").annotate(
        entered=Sum("people", filter=Q(direction="entry"), default=0),
        exited=Sum("people", filter=Q(direction="exit"), default=0),
    )


def live(language):
    now = timezone.now()
    today = timezone.localdate(now)
    start, end = midnight(today), midnight(today + timedelta(days=1))
    by_slot = {
        row["booking__slot_id"]: row for row in entries_by_slot().filter(
            Q(booking__slot__starts_at__gte=start) | Q(entered__gt=F("exited"))
        )
    }
    names = titles(language)
    slots = TimeSlot.objects.filter(active=True, exhibition__status="published")
    upcoming = slots.filter(starts_at__gt=now).first()
    current = slots.filter(starts_at__lte=now, ends_at__gt=now).first()
    show = Exhibition.objects.filter(status="published", start_date__lte=today, end_date__gte=today).first()
    following = Exhibition.objects.filter(status="published", start_date__gt=today).order_by("start_date").first()
    ids = set(by_slot)
    ids.update(s.pk for s in (current, upcoming) if s)
    rows = []
    present = overdue = extended = admissions = 0
    expected = 0
    bands = TimeSlot.objects.filter(pk__in=ids).annotate(
        reserved=Sum("bookings__party_size", filter=Q(bookings__cancelled_at=None), default=0)
    ).order_by("starts_at", "pk")
    for slot in bands:
        totals = by_slot.get(slot.pk, {"entered": 0, "exited": 0})
        inside = totals["entered"] - totals["exited"]
        if start <= slot.starts_at < end:
            admissions += totals["entered"]
        if not inside and slot not in (current, upcoming):
            continue
        present += inside
        if slot.starts_at > now:
            state = "next"
            expected = slot.reserved
        elif slot.exit_by <= now:
            state = "overdue"
            overdue += inside
        elif slot.ends_at <= now:
            state = "extended"
            extended += inside
        else:
            state = "regular"
        rows.append({
            "id": slot.pk, "state": state, "title": names.get(slot.exhibition_id, ""),
            "starts_at": timezone.localtime(slot.starts_at), "ends_at": timezone.localtime(slot.ends_at),
            "exit_by": timezone.localtime(slot.exit_by), "letter": slot.letter,
            "color": COLORS[slot.wristband_color][1], "inside": inside, "reserved": slot.reserved,
            "label": wristband(slot, language), "capacity": slot.capacity,
            "entries": totals["entered"], "exits": totals["exited"],
            "late_minutes": max(0, int((now - slot.exit_by).total_seconds() // 60)),
        })
    featured = show or following
    cover = None
    photo = featured.images.filter(position=0).first() if featured else None
    if photo:
        cover = reverse("exhibitions:image", args=[featured.pk, 0])
    alerts = []
    if overdue:
        alerts.append("late")
    if present >= 54:
        alerts.append("capacity")
    if upcoming and upcoming.starts_at <= now + timedelta(minutes=10):
        alerts.append("soon")
    return {
        "focus_x": photo.focus_x if photo else 50, "focus_y": photo.focus_y if photo else 50,
        "cover": cover, "opening": following.start_date if following else None,
        "timestamp": timezone.localtime(now), "current": names.get(show.pk) if show else None,
        "following": names.get(following.pk) if following else None,
        "present": present, "capacity": 60, "remaining": 60 - present, "expected": expected,
        "admissions": admissions, "extended": extended, "overdue": overdue,
        "regular": present - extended - overdue, "bands": rows, "alerts": alerts,
    }


def operations(slots, now):
    by_day, by_hour = Counter(), Counter()
    reserved = offered = attended = completed = missed = elapsed_capacity = online = onsite = 0
    counts = dict(entries_by_slot().filter(booking__slot__in=slots).values_list("booking__slot_id", "entered"))
    sizes = Counter()
    for slot_id, size, guest in Booking.objects.filter(slot__in=slots, cancelled_at=None).values_list(
        "slot_id", "party_size", "guest_name"
    ):
        sizes[slot_id] += size
        online += int(not guest)
        onsite += int(bool(guest))
    for slot in slots:
        offered += slot.capacity
        reserved += sizes[slot.pk]
        if slot.starts_at > now:
            continue
        instant = timezone.localtime(slot.starts_at)
        arrivals = counts.get(slot.pk, 0)
        by_day[instant.date().isoformat()] += arrivals
        by_hour[instant.strftime("%H:%M")] += arrivals
        attended += arrivals
        elapsed_capacity += slot.capacity
        if slot.ends_at <= now:
            completed += sizes[slot.pk]
            missed += sizes[slot.pk] - arrivals
    return {
        "metrics": {
            "days": len(by_day), "visitors": attended, "daily_average": ratio(attended, len(by_day), 1),
            "booking_rate": ratio(reserved, offered), "occupancy_rate": ratio(attended, elapsed_capacity),
            "absence_rate": ratio(missed, completed), "digital_rate": ratio(online, online + onsite),
        },
        "daily": dict(sorted(by_day.items())), "hourly": dict(sorted(by_hour.items())),
        "channels": {"online": online, "onsite": onsite},
    }


def economics(slots, now):
    daily, methods = Counter(), Counter()
    full = reduced = free = revenue = potential = 0
    arrivals = Movement.objects.filter(
        booking__slot__in=slots, direction="entry"
    ).aggregate(n=Sum("people", default=0))["n"]
    bookings = Booking.objects.filter(slot__in=slots, cancelled_at=None).filter(
        Q(payment_verified_at__isnull=False) | Q(slot__starts_at__gt=now)
    )
    for booking in bookings.iterator():
        amount = booking.total_cents
        if not booking.payment_verified_at:
            potential += amount
            continue
        revenue += amount
        full += booking.full_count
        reduced += booking.reduced_count
        free += booking.free_count
        daily[timezone.localdate(booking.payment_verified_at).isoformat()] += amount
        method = booking.payment_method or ("unknown" if amount else "free")
        methods[method] += amount
    return {
        "metrics": {
            "revenue": revenue, "potential": potential, "average_revenue": ratio(revenue, arrivals, 1),
            "full": full, "reduced": reduced, "free": free,
        },
        "daily": dict(sorted(daily.items())), "methods": dict(methods),
    }


def report(params, language, financial=False):
    now = timezone.now()
    start, end = period(params, timezone.localdate(now))
    names = titles(language)
    selected, comparison = params.get("show"), params.get("compare")
    if comparison and (not selected or financial or comparison == selected):
        raise ValidationError("invalid_comparison")
    ids = [selected, comparison] if comparison else [selected]
    slots = TimeSlot.objects.filter(active=True).exclude(exhibition__status="draft")
    if start:
        slots = slots.filter(starts_at__gte=midnight(start), starts_at__lt=midnight(end + timedelta(days=1)))
    results = []
    for key in ids:
        if key and (not key.isdecimal() or len(key) > 18 or int(key) not in names):
            raise ValidationError("invalid_exhibition")
        subset = slots.filter(exhibition_id=int(key)) if key else slots
        summary = economics(subset, now) if financial else operations(subset, now)
        results.append({"name": names[int(key)] if key else ("All exhibitions" if language == "en" else "Tutte le mostre"), **summary})
    return {"start": start, "end": end, "results": results}
