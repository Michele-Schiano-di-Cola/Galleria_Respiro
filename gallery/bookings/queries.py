from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db.models import F, Q, Sum
from django.utils import timezone

from exhibitions.schedule import archive_cutoff

from .models import Booking, Movement, Notification

ONLINE_NOTICE = timedelta(hours=1)


def bookings():
    return Booking.objects.select_related("slot__exhibition", "user").prefetch_related(
        "slot__exhibition__translations"
    ).annotate(
        entered=Sum("movements__people", filter=Q(movements__direction="entry"), default=0),
        exited=Sum("movements__people", filter=Q(movements__direction="exit"), default=0),
    )


def personal(user):
    return bookings().filter(user=user, slot__starts_at__date__gte=archive_cutoff(timezone.localdate()))


def search(params):
    rows = bookings()
    for key, field in (("slot", "slot_id"), ("exhibition", "slot__exhibition_id"), ("date", "slot__starts_at__date")):
        if params.get(key):
            rows = rows.filter(**{field: params[key]})
    for term in params.get("q", "").split():
        rows = rows.filter(
            Q(booking_code__istartswith=term) | Q(guest_name__icontains=term)
            | Q(user__first_name__icontains=term) | Q(user__last_name__icontains=term)
        )
    return rows.order_by("-slot__starts_at", "-pk")


def filter_state(rows, status, now):
    if not status:
        return rows
    if status in ("cancelled_by_visitor", "cancelled_by_gallery"):
        return rows.filter(cancelled_at__isnull=False, cancelled_by_visitor=status == "cancelled_by_visitor")
    rows = rows.filter(cancelled_at=None)
    if status in ("checked_in", "overdue"):
        deadline = "slot__exit_by__lte" if status == "overdue" else "slot__exit_by__gt"
        return rows.filter(entered__gt=F("exited"), **{deadline: now})
    outside = rows.filter(entered=F("exited"))
    if status == "no_show":
        return outside.filter(entered=0, slot__ends_at__lte=now)
    if status == "completed":
        return outside.filter(Q(entered=F("party_size")) | Q(slot__ends_at__lte=now), entered__gt=0)
    pending = outside.filter(entered__lt=F("party_size"), slot__ends_at__gt=now)
    if status == "confirmed":
        return pending.filter(slot__starts_at__gt=now)
    if status == "in_progress":
        return pending.filter(slot__starts_at__lte=now)
    raise ValidationError("invalid_filter")


def occupancy():
    totals = Movement.objects.aggregate(
        entries=Sum("people", filter=Q(direction="entry"), default=0),
        exits=Sum("people", filter=Q(direction="exit"), default=0),
    )
    return totals["entries"] - totals["exits"]


def attendance():
    now = timezone.now()
    today = timezone.localdate(now)
    rows = bookings().filter(Q(slot__starts_at__date=today) | Q(entered__gt=0))
    present = extended = overdue = 0
    admissions = groups = no_shows = 0
    for booking in rows:
        if timezone.localdate(booking.slot.starts_at) == today:
            admissions += booking.entered
            groups += int(booking.entered > 0)
            no_shows += int(state(booking, now) == "no_show")
        inside = booking.entered - booking.exited
        present += inside
        if now >= booking.slot.exit_by:
            overdue += inside
        elif now >= booking.slot.ends_at:
            extended += inside
    return {
        "admissions_today": admissions, "checked_in_bookings_today": groups,
        "no_show_bookings_today": no_shows,
        "capacity": 60, "present": present, "in_slot": present - extended - overdue,
        "extended": extended, "overdue": overdue, "remaining": 60 - present,
    }


def state(row, now):
    if row.cancelled_at:
        return "cancelled_by_visitor" if row.cancelled_by_visitor else "cancelled_by_gallery"
    if row.entered > row.exited:
        return "overdue" if now >= row.slot.exit_by else "checked_in"
    if row.entered == row.party_size or now >= row.slot.ends_at:
        return "completed" if row.entered else "no_show"
    return "in_progress" if now >= row.slot.starts_at else "confirmed"


def notification_data(user, language):
    notices = Notification.objects.filter(booking__user=user).select_related(
        "booking__slot__exhibition"
    ).prefetch_related("booking__slot__exhibition__translations")
    results = []
    for notice in notices:
        slot = notice.booking.slot
        title = next(
            row.title for row in slot.exhibition.translations.all() if row.language == language
        )
        if notice.kind in ("schedule_updated", "booking_updated"):
            message = "Your visit details have changed." if language == "en" else "I dettagli della visita sono cambiati."
        elif language == "en":
            message = "The gallery has cancelled your booking."
        else:
            message = "La galleria ha annullato la tua prenotazione."
        results.append({
            "message": message, "exhibition_id": slot.exhibition_id,
            "exit_by": timezone.localtime(slot.exit_by), "letter": slot.letter,
            "wristband_color": slot.wristband_color,
            "id": notice.pk, "kind": notice.kind, "reason": notice.reason,
            "exhibition": title, "booking_code": notice.booking.booking_code,
            "starts_at": timezone.localtime(slot.starts_at), "read_at": notice.read_at,
            "created_at": notice.created_at,
        })
    return results
