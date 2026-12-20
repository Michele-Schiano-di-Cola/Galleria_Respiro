from django.db.models import F, Max, Min, Q, Sum
from django.utils import timezone

from bookings.queries import ONLINE_NOTICE

from .models import Exhibition, TimeSlot
from .schedule import archive_cutoff


def exhibitions(staff=False):
    shows = Exhibition.objects.annotate(
        first_slot=Min("slots__starts_at", filter=Q(slots__active=True)),
        last_slot=Max("slots__ends_at", filter=Q(slots__active=True)),
    ).prefetch_related("images", "translations").order_by("start_date", "pk")
    if staff:
        return shows
    cutoff = archive_cutoff(timezone.localdate())
    return shows.filter(
        Q(status=Exhibition.Status.PUBLISHED, last_slot__date__gte=cutoff)
        | Q(status=Exhibition.Status.CANCELLED, end_date__gte=cutoff)
    )


def state(show, now):
    if show.status != Exhibition.Status.PUBLISHED:
        return show.status
    if show.last_slot <= now:
        return "finished"
    if show.first_slot > now:
        return "scheduled"
    return "ongoing"


def slots_for(show):
    return active_slots().filter(exhibition=show)


def available_slots(show_ids, now):
    return active_slots().filter(
        exhibition_id__in=show_ids, starts_at__gte=now + ONLINE_NOTICE, occupied__lt=F("capacity"),
    ).order_by("starts_at")


def active_slots():
    return TimeSlot.objects.filter(active=True).annotate(
        occupied=Sum("bookings__party_size", filter=Q(bookings__cancelled_at=None), default=0)
    )


def attendance(slots, now, group_size):
    previous = None
    estimates = {}
    candidates = {}
    for slot in slots:
        remaining = previous.occupied if previous and previous.exit_by > slot.starts_at else 0
        estimates[slot.pk] = slot.occupied + remaining
        if slot.starts_at >= now + ONLINE_NOTICE and slot.capacity - slot.occupied >= group_size:
            candidates[slot.pk] = estimates[slot.pk]
        previous = slot
    minimum = min(candidates.values(), default=None)
    suggested = {pk for pk, count in candidates.items() if count == minimum}
    return estimates, suggested
