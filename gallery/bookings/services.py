from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from exhibitions.models import Exhibition, TimeSlot

from . import queries
from .models import Booking, Movement, Notification

COUNT_FIELDS = ("full_count", "reduced_count", "free_count")


def require_staff(actor):
    if not actor.is_authenticated or not actor.is_staff or not actor.is_active:
        raise PermissionDenied


def check_capacity(slot, counts, exclude=None):
    if any(type(n) is not int or n < 0 for n in counts) or not 1 <= sum(counts) <= 5:
        raise ValidationError("invalid_party_size")
    others = slot.bookings.filter(cancelled_at=None).exclude(pk=exclude)
    occupied = others.aggregate(n=Sum("party_size", default=0))["n"]
    if occupied + sum(counts) > slot.capacity:
        raise ValidationError("insufficient_capacity")


def get_slot(slot_id):
    if type(slot_id) is not int or not 0 < slot_id < 2**63:
        raise ValidationError("invalid_slot")
    return TimeSlot.objects.select_related("exhibition").get(
        pk=slot_id, active=True, exhibition__status=Exhibition.Status.PUBLISHED
    )


@transaction.atomic
def reserve(user, slot_id, full_count, reduced_count=0, free_count=0, *, guest_name=None, expected_total=None):
    now = timezone.now()
    if guest_name is None:
        if not user.is_authenticated or not user.can_book:
            raise PermissionDenied
        owner = user
        guest_name = ""
    else:
        require_staff(user)
        if not isinstance(guest_name, str) or not 1 <= len(guest_name.strip()) <= 150:
            raise ValidationError("guest_name_required")
        guest_name = guest_name.strip()
        owner = None
    slot = get_slot(slot_id)
    show = slot.exhibition
    if slot.ends_at <= now or (owner and slot.starts_at < now + queries.ONLINE_NOTICE):
        raise ValidationError("booking_closed")
    if owner and Booking.objects.filter(
        user=owner, slot__exhibition=show, cancelled_at=None, slot__exit_by__gt=now
    ).exists():
        raise ValidationError("already_booked")
    check_capacity(slot, (full_count, reduced_count, free_count))
    total = full_count * show.price_cents + reduced_count * show.reduced_price_cents
    if expected_total is not None and (type(expected_total) is not int or expected_total != total):
        raise ValidationError("price_changed")
    return Booking.objects.create(
        user=owner, guest_name=guest_name, slot=slot, full_count=full_count,
        reduced_count=reduced_count, free_count=free_count, unit_price_cents=show.price_cents,
        reduced_price_cents=show.reduced_price_cents, terms_accepted_at=now,
    )


def editable(actor, code):
    if not actor.is_authenticated or not actor.is_active:
        raise PermissionDenied
    rows = queries.bookings() if actor.is_staff else queries.personal(actor)
    booking = rows.get(booking_code=code)
    if booking.cancelled_at or booking.entered:
        raise ValidationError("booking_locked")
    return booking


def reason_for(actor, reason):
    if actor.is_staff:
        if not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 500:
            raise ValidationError("reason_required")
        return reason.strip()
    return ""


@transaction.atomic
def change(actor, code, data):
    booking = editable(actor, code)
    reason = reason_for(actor, data.get("reason"))
    target = get_slot(data.get("slot_id", booking.slot_id))
    if target.exhibition_id != booking.slot.exhibition_id:
        raise ValidationError("different_exhibition")
    deadline = timezone.now() + queries.ONLINE_NOTICE
    if min(booking.slot.starts_at, target.starts_at) < deadline:
        raise ValidationError("editing_closed")
    counts = [data.get(name, getattr(booking, name)) for name in COUNT_FIELDS]
    check_capacity(target, counts, booking.pk)
    booking.slot = target
    booking.full_count, booking.reduced_count, booking.free_count = counts
    booking.save(update_fields=["slot", *COUNT_FIELDS])
    if actor.is_staff and booking.user_id:
        Notification.objects.create(booking=booking, kind="booking_updated", reason=reason)
    return booking


@transaction.atomic
def cancel(actor, code, reason=""):
    booking = editable(actor, code)
    now = timezone.now()
    if booking.slot.starts_at < now + queries.ONLINE_NOTICE:
        raise ValidationError("cancellation_closed")
    booking.cancelled_at = now
    booking.cancelled_by_visitor = not actor.is_staff
    booking.cancellation_reason = reason_for(actor, reason)
    booking.save(update_fields=["cancelled_at", "cancelled_by_visitor", "cancellation_reason"])
    if actor.is_staff and booking.user_id:
        Notification.objects.create(booking=booking, kind="booking_cancelled", reason=booking.cancellation_reason)
    return booking


@transaction.atomic
def record_movement(actor, code, direction, people, payment_verified=False, payment_method=None, *, expected=None):
    require_staff(actor)
    if type(people) is not int or not 1 <= people <= 5:
        raise ValidationError("invalid_people")
    booking = queries.bookings().get(booking_code=code)
    now = timezone.now()
    if expected is not None:
        snapshot = {key: getattr(booking, key) for key in ("entered", "exited", "slot_id", *COUNT_FIELDS)}
        if expected != snapshot:
            raise ValidationError("booking_changed")
    if direction == Movement.Direction.ENTRY:
        if booking.cancelled_at or not booking.slot.active or booking.slot.exhibition.status != Exhibition.Status.PUBLISHED:
            raise ValidationError("booking_locked")
        if not booking.slot.starts_at <= now < booking.slot.ends_at:
            raise ValidationError("outside_entry_window")
        if booking.entered + people > booking.party_size:
            raise ValidationError("too_many_entries")
        if queries.occupancy() + people > 60:
            raise ValidationError("gallery_full")
        if not booking.payment_verified_at:
            if payment_verified is not True:
                raise ValidationError("payment_check_required")
            if booking.total_cents == 0:
                payment_method = Booking.Payment.FREE
            elif payment_method not in (Booking.Payment.CASH, Booking.Payment.CARD, Booking.Payment.OTHER):
                raise ValidationError("payment_method_required")
            booking.payment_method = payment_method
            booking.payment_verified_at = now
            booking.save(update_fields=["payment_verified_at", "payment_method"])
    elif direction == Movement.Direction.EXIT:
        if booking.exited + people > booking.entered:
            raise ValidationError("too_many_exits")
    else:
        raise ValidationError("invalid_direction")
    Movement.objects.create(booking=booking, staff=actor, direction=direction, people=people)
    return booking


def detach_account(user):
    now = timezone.now()
    Notification.objects.filter(booking__user=user).delete()
    user.bookings.filter(slot__starts_at__gt=now, cancelled_at=None).update(
        cancelled_at=now, cancelled_by_visitor=True
    )


def apply_booking_changes(affected, reason, now):
    cancelled = []
    notices = []
    for booking, kind in affected:
        if kind != "schedule_updated":
            booking.cancelled_at = now
            booking.cancellation_reason = reason
            cancelled.append(booking)
        if booking.user_id:
            notices.append(Notification(booking=booking, kind=kind, reason=reason))
    Booking.objects.bulk_update(cancelled, ["cancelled_at", "cancellation_reason"])
    Notification.objects.bulk_create(notices)
