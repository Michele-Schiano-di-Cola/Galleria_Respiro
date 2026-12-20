import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Booking(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="bookings")
    guest_name = models.CharField(max_length=150, blank=True)
    terms_accepted_at = models.DateTimeField(null=True)
    class Payment(models.TextChoices):
        CASH = "cash"
        CARD = "card"
        OTHER = "other"
        FREE = "free"

    payment_method = models.CharField(max_length=8, choices=Payment, blank=True, default="")
    payment_verified_at = models.DateTimeField(null=True)
    cancelled_by_visitor = models.BooleanField(default=False)
    slot = models.ForeignKey("exhibitions.TimeSlot", on_delete=models.PROTECT, related_name="bookings")
    booking_code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    full_count = models.PositiveSmallIntegerField(default=0)
    reduced_count = models.PositiveSmallIntegerField(default=0)
    free_count = models.PositiveSmallIntegerField(default=0)
    party_size = models.GeneratedField(
        expression=F("full_count") + F("reduced_count") + F("free_count"),
        output_field=models.IntegerField(),
        db_persist=True,
    )
    unit_price_cents = models.PositiveIntegerField()
    reduced_price_cents = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(payment_method__in=["", "cash", "card", "other", "free"]),
                name="valid_payment_method",
            ),
            models.CheckConstraint(condition=Q(party_size__range=(1, 5)), name="group_size"),
            models.UniqueConstraint(
                fields=["user", "slot"], condition=Q(cancelled_at=None), name="active_slot_booking"
            ),
        ]

    @property
    def total_cents(self):
        return self.full_count * self.unit_price_cents + self.reduced_count * self.reduced_price_cents


class Notification(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="notifications")
    kind = models.CharField(max_length=32)
    reason = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class Movement(models.Model):
    class Direction(models.TextChoices):
        ENTRY = "entry"
        EXIT = "exit"

    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name="movements")
    staff = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    direction = models.CharField(max_length=5, choices=Direction)
    people = models.PositiveSmallIntegerField()
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(people__range=(1, 5)), name="valid_movement_size"),
            models.CheckConstraint(condition=Q(direction__in=["entry", "exit"]), name="valid_movement_direction"),
        ]
