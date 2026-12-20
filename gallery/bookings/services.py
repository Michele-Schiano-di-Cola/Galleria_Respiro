from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from exhibitions.models import Exhibition, TimeSlot

from .models import Booking, Notification


@transaction.atomic
def reserve(user, slot_id, full_count, reduced_count=0, free_count=0):
    if not user.is_authenticated or not user.can_book:
        raise PermissionDenied
    counts = (full_count, reduced_count, free_count)
    if any(type(n) is not int or n < 0 for n in counts) or not 1 <= sum(counts) <= 5:
        raise ValidationError("invalid_party_size")
    slot = TimeSlot.objects.select_related("exhibition").get(pk=slot_id, active=True)
    show = slot.exhibition
    now = timezone.now()
    if show.status != Exhibition.Status.PUBLISHED or slot.starts_at <= now:
        raise ValidationError("unavailable_slot")
    active = Booking.objects.filter(cancelled_at=None)
    if active.filter(user=user, slot__exhibition=show, slot__exit_by__gt=now).exists():
        raise ValidationError("already_booked")
    occupied = active.filter(slot=slot).aggregate(n=Sum("party_size", default=0))["n"]
    if occupied + sum(counts) > slot.capacity:
        raise ValidationError("insufficient_capacity")
    return Booking.objects.create(
        user=user, slot=slot, full_count=full_count, reduced_count=reduced_count,
        free_count=free_count, unit_price_cents=show.price_cents,
        reduced_price_cents=show.reduced_price_cents,
    )


def apply_booking_changes(affected, reason, now):
    cancelled = []
    notices = []
    for booking, kind in affected:
        if kind != "schedule_updated":
            booking.cancelled_at = now
            booking.cancellation_reason = reason
            cancelled.append(booking)
        notices.append(Notification(booking=booking, kind=kind, reason=reason))
    Booking.objects.bulk_update(cancelled, ["cancelled_at", "cancellation_reason"])
    Notification.objects.bulk_create(notices)
