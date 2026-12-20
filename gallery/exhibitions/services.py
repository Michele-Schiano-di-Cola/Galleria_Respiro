import json
from collections import defaultdict

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac

from bookings.models import Booking
from bookings.services import apply_booking_changes

from .forms import apply_fields, validate_publication
from .models import Exhibition, TimeSlot
from .schedule import generate_slots

Status = Exhibition.Status


def require_staff(user):
    if not user.is_authenticated or not user.is_active or not user.is_staff:
        raise PermissionDenied


def save_content(show, translations):
    show.save()
    for row in translations.values():
        row.exhibition = show
        row.save()


@transaction.atomic
def create_draft(actor, data):
    require_staff(actor)
    show = Exhibition()
    translations = apply_fields(show, data)
    save_content(show, translations)
    return show


@transaction.atomic
def delete_draft(actor, pk, revision=None):
    require_staff(actor)
    show = Exhibition.objects.get(pk=pk)
    if revision is not None and revision != show.revision:
        raise ValidationError("stale_revision")
    if show.status != Status.DRAFT:
        raise ValidationError("only_drafts_can_be_deleted")
    show.delete()


def proposed_slots(show, translations, now):
    validate_publication(show, translations)
    if not show.start_date or not show.end_date:
        raise ValidationError("missing_dates")
    overlap = Exhibition.objects.filter(
        status=Status.PUBLISHED, start_date__lte=show.end_date, end_date__gte=show.start_date
    ).exclude(pk=show.pk)
    if overlap.exists():
        raise ValidationError("overlapping_exhibition")
    future = {slot.starts_at: slot for slot in generate_slots(show) if slot.starts_at > now}
    if not future:
        raise ValidationError("no_future_slots")
    first = next(iter(future.values()))
    running = TimeSlot.objects.filter(active=True, starts_at__lte=now, exit_by__gt=first.starts_at)
    for slot in running:
        if slot.exhibition_id != show.pk:
            raise ValidationError("conflict_with_current_visitors")
        if first.starts_at < slot.ends_at or (
            first.starts_at < slot.exit_by and first.capacity + slot.capacity > 60
        ):
            raise ValidationError("conflict_with_current_visitors")
    return future


def plan_changes(show, future, now):
    current = show.slots.filter(active=True, starts_at__gt=now)
    bookings = Booking.objects.filter(slot__in=current, cancelled_at=None).order_by("-created_at", "-pk")
    groups = defaultdict(list)
    for booking in bookings:
        groups[booking.slot_id].append(booking)

    retired = []
    changed = []
    affected = []
    for old in current:
        new = future.get(old.starts_at)
        parties = groups[old.pk]
        if not new or new.ends_at != old.ends_at:
            retired.append(old.pk)
            kind = "exhibition_cancelled" if show.status == Status.CANCELLED else "slot_removed"
            affected.extend((booking, kind) for booking in parties)
            continue
        future.pop(old.starts_at)
        occupied = sum(booking.party_size for booking in parties)
        rescheduled = (old.exit_by, old.letter, old.wristband_color) != (
            new.exit_by, new.letter, new.wristband_color
        )
        for booking in parties:
            if occupied > new.capacity:
                affected.append((booking, "capacity_reduced"))
                occupied -= booking.party_size
            elif rescheduled:
                affected.append((booking, "schedule_updated"))
        if rescheduled or old.capacity != new.capacity:
            new.pk = old.pk
            changed.append(new)
    return retired, changed, affected


def summary(show, action, changes, affected, reason):
    cancelled = [b for b, kind in affected if kind != "schedule_updated"]
    details = [(b.pk, b.slot_id, b.party_size, kind) for b, kind in affected]
    payload = json.dumps([show.pk, show.revision, action, changes, details, reason], sort_keys=True)
    return {
        "cancelled_bookings": len(cancelled),
        "cancelled_visitors": sum(b.party_size for b in cancelled),
        "notifications": sum(1 for booking, _ in affected if booking.user_id),
        "requires_confirmation": bool(affected) or action == "cancel",
        "confirmation": salted_hmac("exhibitions.changes", payload, algorithm="sha256").hexdigest(),
    }


@transaction.atomic
def change_exhibition(actor, pk, action, changes, reason="", confirmation=None, preview=False, *,
                      review_without_reason=False):
    require_staff(actor)
    show = Exhibition.objects.get(pk=pk)
    now = timezone.now()
    if action not in ("edit", "publish", "cancel") or show.status == Status.CANCELLED:
        raise ValidationError("invalid_operation")
    if action == "cancel" and not actor.is_superuser:
        raise PermissionDenied
    if not isinstance(reason, str) or len(reason) > 500:
        raise ValidationError("invalid_reason")
    reason = reason.strip()
    if show.status == Status.PUBLISHED and not show.slots.filter(active=True, ends_at__gt=now).exists():
        raise ValidationError("exhibition_finished")
    if action == "cancel":
        if show.status != Status.PUBLISHED or changes:
            raise ValidationError("cannot_cancel")
        translations = {}
        show.status = Status.CANCELLED
        show.cancellation_reason = reason
        future = {}
    else:
        original_start = show.start_date
        original_duration = show.slot_minutes
        translations = apply_fields(show, changes)
        if action == "publish":
            if show.status != Status.DRAFT:
                raise ValidationError("already_published")
            show.status = Status.PUBLISHED
        if show.status == Status.DRAFT:
            if not preview:
                show.revision += 1
                save_content(show, translations)
            return show, None
        if show.slots.filter(active=True, starts_at__lte=now).exists() and original_start != show.start_date:
            raise ValidationError("cannot_rewrite_past")
        if original_duration != show.slot_minutes and Booking.objects.filter(
            slot__exhibition=show, slot__starts_at__gt=now, cancelled_at=None
        ).exists():
            raise ValidationError("duration_locked")
        future = proposed_slots(show, translations, now)

    retired, changed, affected = plan_changes(show, future, now)
    impact = summary(show, action, changes, affected, "" if review_without_reason else reason)
    needs_confirmation = bool(affected) or action == "cancel"
    if preview or (needs_confirmation and not reason) or (
        (needs_confirmation or confirmation is not None) and confirmation != impact["confirmation"]
    ):
        return None, impact
    show.revision += 1
    save_content(show, translations)
    TimeSlot.objects.filter(pk__in=retired).update(active=False)
    TimeSlot.objects.bulk_update(changed, ["capacity", "exit_by", "letter", "wristband_color"])
    TimeSlot.objects.bulk_create(future.values())
    apply_booking_changes(affected, reason, now)
    return show, impact
