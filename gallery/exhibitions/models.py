from django.db import models
from django.db.models import F, Q


class Exhibition(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft"
        PUBLISHED = "published"
        CANCELLED = "cancelled"

    status = models.CharField(max_length=12, choices=Status, default=Status.DRAFT)
    artists = models.JSONField(default=list, blank=True)
    categories = models.JSONField(default=list, blank=True)
    artwork_count = models.PositiveIntegerField(null=True, blank=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)
    first_opening = models.TimeField(null=True, blank=True)
    last_closing = models.TimeField(null=True, blank=True)
    excluded_dates = models.JSONField(default=list, blank=True)
    disabled_slots = models.JSONField(default=list, blank=True)
    slot_minutes = models.PositiveSmallIntegerField(default=60)
    slot_capacity = models.PositiveSmallIntegerField(default=30)
    allow_extension = models.BooleanField(default=False)
    price_cents = models.PositiveIntegerField(null=True, blank=True)
    reduced_price_cents = models.PositiveIntegerField(null=True, blank=True)
    cancellation_reason = models.CharField(max_length=500, blank=True)
    revision = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="ordered_dates"),
            models.CheckConstraint(condition=Q(slot_minutes__in=[60, 120]), name="slot_duration"),
            models.CheckConstraint(condition=Q(slot_capacity__in=[30, 35, 40]), name="slot_capacity"),
            models.CheckConstraint(
                condition=Q(allow_extension=False) | Q(slot_capacity=30), name="safe_extension"
            ),
            models.CheckConstraint(
                condition=Q(reduced_price_cents__lte=F("price_cents")), name="valid_reduced_price"
            ),
        ]


class ExhibitionTranslation(models.Model):
    exhibition = models.ForeignKey(Exhibition, on_delete=models.CASCADE, related_name="translations")
    language = models.CharField(max_length=2, choices=[("it", "Italiano"), ("en", "English")])
    title = models.CharField(max_length=200, blank=True)
    theme = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True, max_length=15000)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["exhibition", "language"], name="one_translation"),
            models.CheckConstraint(condition=Q(language__in=["it", "en"]), name="supported_language"),
        ]


class ExhibitionImage(models.Model):
    exhibition = models.ForeignKey(Exhibition, on_delete=models.CASCADE, related_name="images")
    position = models.PositiveSmallIntegerField()
    image = models.ImageField(upload_to="exhibitions/")
    alt_it = models.CharField(max_length=250)
    alt_en = models.CharField(max_length=250)
    focus_x = models.PositiveSmallIntegerField(default=50)
    focus_y = models.PositiveSmallIntegerField(default=50)

    class Meta:
        ordering = ["position"]
        constraints = [
            models.CheckConstraint(condition=Q(focus_x__lte=100, focus_y__lte=100), name="image_focus_range"),
            models.UniqueConstraint(fields=["exhibition", "position"], name="one_image_per_position"),
            models.CheckConstraint(condition=Q(position__lte=5), name="six_image_positions"),
        ]


class TimeSlot(models.Model):
    exhibition = models.ForeignKey(Exhibition, on_delete=models.CASCADE, related_name="slots")
    starts_at = models.DateTimeField()
    ends_at = models.DateTimeField()
    exit_by = models.DateTimeField()
    letter = models.CharField(max_length=1)
    wristband_color = models.CharField(max_length=16)
    capacity = models.PositiveSmallIntegerField()
    active = models.BooleanField(default=True)

    class Meta:
        ordering = ["starts_at", "pk"]
        constraints = [
            models.UniqueConstraint(fields=["starts_at"], condition=Q(active=True), name="unique_active_start"),
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="ordered_slot"),
            models.CheckConstraint(condition=Q(exit_by__gte=F("ends_at")), name="ordered_exit"),
            models.CheckConstraint(condition=Q(capacity__in=[30, 35, 40]), name="valid_slot_capacity"),
            models.CheckConstraint(
                condition=Q(exit_by=F("ends_at")) | Q(capacity=30), name="extension_requires_thirty"
            ),
        ]
