import csv
from collections import Counter
from datetime import datetime
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from bookings.management.commands.seed_demo import DATA
from bookings.models import Booking, Movement
from dashboard.queries import economics, operations
from exhibitions.models import Exhibition, ExhibitionImage, TimeSlot


@override_settings(DEBUG=True)
class DemoTests(TestCase):
    def setUp(self):
        media = TemporaryDirectory()
        self.addCleanup(media.cleanup)
        self.root = Path(media.name)
        self.enterContext(override_settings(MEDIA_ROOT=self.root))
        self.output = StringIO()

    def seed(self):
        call_command("seed_demo", stdout=self.output)

    def test_seed_and_repeat(self):
        self.seed()
        self.seed()
        self.assertIn("No changes", self.output.getvalue())
        self.assertEqual(User.objects.count(), 204)
        self.assertEqual(User.objects.filter(is_staff=True).count(), 4)
        self.assertEqual(User.objects.filter(is_superuser=True).count(), 1)
        images = list(ExhibitionImage.objects.all())
        self.assertEqual(sorted(Counter(photo.exhibition_id for photo in images).values()), [2, 3, 3])
        for photo in images:
            self.assertTrue(photo.image.storage.exists(photo.image.name))
            self.assertTrue(photo.alt_it and photo.alt_en)
        self.assertEqual(Booking.objects.count(), 1082)
        self.assertEqual(Booking.objects.filter(cancelled_at__isnull=False).count(), 41)
        self.assertEqual(TimeSlot.objects.count(), 192)
        now = timezone.make_aware(datetime(2026, 12, 20))
        slots = TimeSlot.objects.all()
        self.assertEqual(operations(slots, now)["metrics"]["visitors"], 1635)
        self.assertEqual(economics(slots, now)["metrics"]["revenue"], 1508300)
        self.assertFalse(Movement.objects.filter(recorded_at__gte=now).exists())
        self.assertFalse(Booking.objects.filter(created_at__gt=now).exists())
        counters = {slot.pk: Counter() for slot in slots}
        for booking in Booking.objects.all():
            counts = counters[booking.slot_id]
            if booking.cancelled_at:
                self.assertLess(booking.created_at, booking.cancelled_at)
                counts["cancelled_people"] += booking.party_size
            else:
                counts["active_groups"] += 1
                counts["reserved_people"] += booking.party_size
                if booking.payment_verified_at:
                    counts["revenue_cents"] += booking.total_cents
        for movement in Movement.objects.select_related("booking"):
            key = "entries" if movement.direction == "entry" else "exits"
            counters[movement.booking.slot_id][key] += movement.people
        by_time = {timezone.localtime(s.starts_at).strftime("%Y-%m-%dT%H:%M"): s for s in slots}
        with (DATA / "slots.csv").open(encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                slot = by_time.pop(row["local_start"])
                counts = counters[slot.pk]
                self.assertEqual(slot.capacity, int(row["capacity"]))
                for key in ("active_groups", "reserved_people", "cancelled_people", "entries", "exits", "revenue_cents"):
                    self.assertEqual(counts[key], int(row[key]), row["local_start"])
        self.assertFalse(by_time)

    def test_missing_image_preserves_empty_database(self):
        with self.assertRaisesMessage(CommandError, "Missing image: weather-4.jpg"):
            call_command("seed_demo", images=self.root, stdout=self.output)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Exhibition.objects.exists())
        self.assertFalse(list(self.root.rglob("*.jpg")))

    def test_preserves_existing_users(self):
        User.objects.create_user("existing@example.test")
        with self.assertRaises(CommandError):
            self.seed()
        self.assertEqual(User.objects.count(), 1)
        self.assertFalse(Exhibition.objects.exists())

    @patch("bookings.management.commands.seed_demo.load_bookings", side_effect=CommandError("invalid"))
    def test_rollback_removes_images(self, mocked):
        with self.assertRaises(CommandError):
            self.seed()
        self.assertFalse(User.objects.exists())
        self.assertFalse(Exhibition.objects.exists())
        self.assertFalse(list(self.root.rglob("*.jpg")))

    @override_settings(DEBUG=False)
    def test_disabled_outside_debug(self):
        with self.assertRaises(CommandError):
            self.seed()
