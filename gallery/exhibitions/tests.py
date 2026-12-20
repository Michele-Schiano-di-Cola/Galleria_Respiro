import json
from datetime import date, datetime, timedelta
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from accounts.models import User
from bookings.models import Booking, Notification
from bookings.services import reserve

from .models import Exhibition, TimeSlot
from .schedule import archive_cutoff, generate_slots, opening_hours


def image_file():
    buffer = BytesIO()
    Image.new("RGB", (40, 30), "green").save(buffer, "PNG")
    return SimpleUploadedFile("cover.png", buffer.getvalue(), content_type="image/png")


def details(**changes):
    return {
        "artists": ["Rosa Gialli", "Gino Verdi"],
        "categories": ["sculpture", "painting"],
        "artwork_count": 24, "start_date": "2027-01-15", "end_date": "2027-01-17",
        "price_cents": 1500, "reduced_price_cents": 800,
        "slot_minutes": 60, "slot_capacity": 35, "allow_extension": False,
        "translations": {
            "it": {"title": "Il mare", "theme": "Napoli", "description": "Mostra collettiva"},
            "en": {"title": "The sea", "theme": "Naples", "description": "Group exhibition"},
        },
    } | changes


class ScheduleTests(TestCase):
    def test_calendar(self):
        for day in ("2027-01-01", "2027-01-06", "2027-03-28", "2027-03-29", "2027-04-25",
                    "2027-05-01", "2027-06-02", "2027-08-15", "2026-09-19", "2026-10-04",
                    "2027-11-01", "2027-12-08", "2027-12-25", "2027-12-26", "2027-01-18"):
            self.assertIsNone(opening_hours(date.fromisoformat(day)), day)
        self.assertIsNotNone(opening_hours(date(2027, 1, 17)))
        self.assertIsNotNone(opening_hours(date(2025, 10, 4)))
        self.assertEqual(archive_cutoff(date(2028, 2, 29)), date(2026, 2, 28))

    def test_all_twelve_capacity_combinations(self):
        for minutes in (60, 120):
            for capacity in (30, 35, 40):
                for extend in (False, True):
                    show = Exhibition(slot_minutes=minutes, slot_capacity=capacity, allow_extension=extend)
                    if extend and capacity != 30:
                        with self.assertRaises(ValidationError):
                            show.full_clean()
                        with self.assertRaises(IntegrityError), transaction.atomic():
                            show.save()
                    else:
                        show.full_clean()

    def test_schedule_does_not_extend_across_breaks_or_closing(self):
        show = Exhibition(
            start_date=date(2027, 1, 15), end_date=date(2027, 1, 17),
            disabled_slots=["2027-01-15T12:00"], excluded_dates=["2027-01-16"],
            slot_minutes=120, allow_extension=True,
        )
        slots = list(generate_slots(show))
        self.assertEqual(len(slots), 8)
        self.assertEqual(slots[0].exit_by.hour, 12)
        self.assertEqual(slots[1].letter, "C")
        self.assertEqual(slots[1].exit_by.hour, 18)
        self.assertEqual(slots[3].exit_by.hour, 20)
        self.assertEqual(slots[4].letter, "A")
        self.assertEqual(slots[-1].exit_by.hour, 18)


class ExhibitionTests(TestCase):
    staff_path = "/api/staff/exhibitions/"
    public_path = "/api/exhibitions/"
    notices_path = "/api/accounts/notifications/"

    @classmethod
    def setUpTestData(cls):
        cls.head = User.objects.create_superuser("head@example.org", "Local-secret-3671")
        cls.admin = User.objects.create_user("admin@example.org", is_staff=True)
        cls.people = [User.objects.create_user(f"user{i}@example.org") for i in range(10)]

    def setUp(self):
        storage = TemporaryDirectory()
        self.addCleanup(storage.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=storage.name))
        self.clock = self.enterContext(patch("django.utils.timezone.now"))
        self.clock.return_value = timezone.make_aware(datetime(2027, 1, 5, 9))
        self.client.force_login(self.admin)

    def send(self, path, data, status=200):
        response = self.client.post(path, data, content_type="application/json")
        self.assertEqual(response.status_code, status, response.content[:500])
        return response.json()

    def upload(self, position=0, status=201):
        response = self.client.post(self.public + f"images/{position}/", {
            "image": image_file(), "alt_it": "Mare", "alt_en": "Sea",
        })
        self.assertEqual(response.status_code, status, response.content[:300])

    def draft(self, fields=None):
        data = self.send(self.staff_path, fields if fields is not None else details(), 201)
        self.staff = self.staff_path + str(data["id"]) + "/"
        self.public = self.public_path + str(data["id"]) + "/"
        self.show = Exhibition.objects.get(pk=data["id"])

    def publish(self, **changes):
        self.draft(details(**changes))
        self.upload()
        self.send(self.staff, {"action": "publish"})
        self.show.refresh_from_db()
        self.slot = self.show.slots.first()

    def confirm(self, data):
        data["reason"] = "Cambio di programma"
        initial = self.send(self.staff, data, 409)["impact"]
        data["confirmation"] = initial["confirmation"]
        return self.send(self.staff, data)["impact"]

    def editor_save(self, data, status=200, **uploads):
        response = self.client.post(self.staff_path + "save/", {"data": json.dumps(data), **uploads})
        self.assertEqual(response.status_code, status, response.content[:500])
        return response.json()

    def test_management_permissions_and_language(self):
        path = "/dashboard/exhibitions/"
        self.assertContains(self.client.get(path), "Gestione mostre")
        self.assertNotContains(self.client.get(path), 'id="cancel"')
        self.client.force_login(self.head)
        self.client.cookies["django_language"] = "en"
        page = self.client.get(path)
        self.assertContains(page, 'id="cancel"')
        self.assertContains(page, "Dates and slots")
        self.client.force_login(self.people[0])
        self.assertEqual(self.client.get(path).status_code, 403)
        self.assertEqual(self.client.post(self.staff_path + "save/").status_code, 403)
        self.assertEqual(self.client.post(self.staff_path + "calendar/").status_code, 403)
        self.assertEqual(Client().get(path).status_code, 403)

    def test_editor_calendar_is_read_only_and_includes_disabled_choices(self):
        url = self.staff_path + "calendar/"
        calendar = {"start_date": "2027-01-03", "end_date": "2027-01-06", "slot_minutes": 120,
                    "excluded_dates": ["2027-01-05"], "disabled_slots": ["2027-01-03T10:00"]}
        slots = self.send(url, calendar)["slots"]
        self.assertEqual(len(slots), 8)
        self.assertEqual(slots[0]["start"], "2027-01-03T10:00")
        self.assertEqual(slots[-1]["start"], "2027-01-05T16:00")
        self.assertEqual(slots[-1]["letter"], "D")
        self.assertTrue(slots[0]["started"])
        self.assertFalse(slots[-1]["started"])
        self.assertFalse(Exhibition.objects.exists())
        self.send(url, calendar | {"first_opening": "11:00"}, 400)

    def test_editor_publishes_cover_updates_captions_and_checks_revision(self):
        data = {"action": "publish", "changes": details(), "photos": {"0": {"alt_it": "Mare", "alt_en": "Sea"}}}
        saved = self.editor_save(data, **{"0": image_file()})
        show = Exhibition.objects.get(pk=saved["id"])
        self.assertEqual(show.status, "published")
        self.assertEqual(show.slots.count(), 28)
        original = show.images.get().image.name
        edit = saved | {"action": "edit", "photos": {"0": {"alt_it": "Porto", "alt_en": "Port"}}}
        self.editor_save(edit)
        self.assertEqual(show.images.get().image.name, original)
        self.assertEqual(show.images.get().alt_it, "Porto")
        self.editor_save(edit, 400)
        self.assertEqual(self.client.get(self.staff_path).json()["exhibitions"][0]["capacity"], 980)

    def test_editor_rolls_back_invalid_publication_and_image_changes(self):
        data = {"action": "publish", "changes": details(), "photos": {"0": {"alt_it": "Mare", "alt_en": "Sea"}}}
        self.editor_save(data, 400)
        self.assertFalse(Exhibition.objects.exists())
        invalid = data | {"changes": details(artists=[])}
        self.editor_save(invalid, 400, **{"0": image_file()})
        self.assertFalse(Exhibition.objects.exists())
        self.publish()
        old = self.show.images.get().image.name
        self.editor_save({"action": "edit", "id": self.show.pk, "revision": self.show.revision,
                          "photos": {"0": None}}, 400)
        self.assertEqual(self.show.images.get().image.name, old)

    def test_editor_draft_delete_and_stale_delete(self):
        saved = self.editor_save({"action": "draft", "changes": {}})
        url = self.staff_path + str(saved["id"]) + "/"
        self.editor_save(saved | {"action": "draft", "changes": details()})
        self.assertEqual(self.client.delete(url, saved, content_type="application/json").status_code, 400)
        self.assertEqual(self.client.delete(url).status_code, 200)

    def test_editor_confirms_actual_impact_after_changes(self):
        self.publish()
        reserve(self.people[0], self.slot.pk, 2)
        changes = {"disabled_slots": ["2027-01-15T10:00"]}
        impact = self.send(self.staff, {"preview": True, "changes": changes})["impact"]
        data = {"id": self.show.pk, "revision": self.show.revision, "action": "edit",
                "changes": changes, "confirmation": impact["confirmation"], "reason": "Restauro"}
        reserve(self.people[1], self.slot.pk, 3)
        new_impact = self.editor_save(data, 409)["impact"]
        self.assertEqual(new_impact["cancelled_visitors"], 5)
        self.assertFalse(Notification.objects.exists())
        self.editor_save(data | {"confirmation": new_impact["confirmation"]})
        self.assertEqual(Notification.objects.filter(reason="Restauro").count(), 2)
        self.assertFalse(self.show.slots.filter(pk=self.slot.pk, active=True).exists())

    def test_existing_images_default_to_centre_and_focus_edits_preserve_files(self):
        self.publish()
        photo = self.show.images.get()
        self.assertEqual((photo.focus_x, photo.focus_y), (50, 50))
        fields = {"alt_it": photo.alt_it, "alt_en": photo.alt_en, "focus_x": 0, "focus_y": 100}
        saved = self.editor_save({
            "action": "edit", "id": self.show.pk, "revision": self.show.revision, "photos": {"0": fields}
        })
        result = self.client.get(self.staff).json()["images"][0]
        self.assertEqual((result["focus_x"], result["focus_y"]), (0, 100))
        self.assertEqual(self.show.images.get().image.name, photo.image.name)
        self.editor_save(saved | {"action": "edit", "photos": {"0": {"alt_it": "Onde", "alt_en": "Waves"}}})
        public = Client().get(self.public).json()["images"][0]
        self.assertEqual((public["focus_x"], public["focus_y"]), (0, 100))
        self.assertNotIn("alt_en", public)
        self.assertContains(self.client.get("/exhibitions/"), "object-position: 0% 100%")
        self.assertContains(self.client.get(f"/exhibitions/{self.show.pk}/"), "--focus: 0% 100%")

    def test_editor_rejects_invalid_focus_without_changes(self):
        self.publish()
        for value in (101, -1, True, 3.5, None, "20%"):
            with self.subTest(value=value):
                self.editor_save({
                    "id": self.show.pk, "revision": self.show.revision, "action": "edit",
                    "changes": {"slot_capacity": 40},
                    "photos": {"0": {"alt_it": "Porto", "alt_en": "Port", "focus_y": value}},
                }, 400)
        self.show.refresh_from_db()
        self.assertEqual(self.show.slot_capacity, 35)
        self.assertEqual(self.show.images.get().focus_y, 50)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.show.images.update(focus_x=101)

    def test_independent_focal_points_on_upload_and_replacement(self):
        saved = self.editor_save({
            "action": "publish", "changes": details(),
            "photos": {"0": {"alt_it": "Mare", "alt_en": "Sea", "focus_x": 32, "focus_y": 65}},
        }, **{"0": image_file()})
        url = self.public_path + str(saved["id"]) + "/"
        response = self.client.post(url + "images/1/", {
            "image": image_file(), "alt_it": "Vela", "alt_en": "Sail", "focus_x": "11", "focus_y": "85",
        })
        self.assertEqual(response.status_code, 201)
        photos = Client().get(url).json()["images"]
        self.assertEqual([(row["focus_x"], row["focus_y"]) for row in photos], [(32, 65), (11, 85)])
        self.assertContains(self.client.get(f"/exhibitions/{saved['id']}/"), "--focus: 11% 85%", count=2)
        self.client.post(url + "images/1/", {"image": image_file(), "alt_it": "Luna", "alt_en": "Moon"})
        photo = Client().get(url).json()["images"][1]
        self.assertEqual((photo["focus_x"], photo["focus_y"]), (50, 50))

    def test_editor_head_only_cancellation(self):
        self.publish()
        data = {"id": self.show.pk, "revision": self.show.revision, "action": "cancel", "reason": "Chiusura"}
        self.editor_save(data, 403)
        self.client.force_login(self.head)
        impact = self.editor_save(data, 409)["impact"]
        self.editor_save(data | {"confirmation": impact["confirmation"]})
        self.show.refresh_from_db()
        self.assertEqual(self.show.status, "cancelled")

    def test_incomplete_draft_visibility_and_delete(self):
        self.draft({})
        self.send(self.staff, {"action": "publish"}, 400)
        self.upload()
        self.assertEqual(Client().get(self.public).status_code, 404)
        self.assertEqual(Client().get(self.public + "images/0/").status_code, 404)
        self.assertFalse(Client().get(self.public_path).json()["exhibitions"])
        self.assertEqual(self.client.delete(self.staff).status_code, 200)
        self.assertFalse(Exhibition.objects.exists())

    def test_permissions_and_csrf(self):
        self.draft()
        self.assertEqual(Client().get(self.staff_path).status_code, 401)
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.admin)
        self.assertEqual(browser.post(self.staff_path, {}, content_type="application/json").status_code, 403)
        self.client.force_login(self.people[0])
        self.send(self.staff_path, details(), 403)
        self.send(self.staff, {"action": "publish"}, 403)
        self.upload(status=403)
        self.assertEqual(self.client.delete(self.staff).status_code, 403)

    def test_cover_and_translations_required(self):
        self.draft()
        self.send(self.staff, {"action": "publish"}, 400)
        self.upload()
        self.send(self.staff, {"changes": {"translations": {"en": {"title": ""}}}})
        self.send(self.staff, {"action": "publish"}, 400)
        self.assertEqual(TimeSlot.objects.count(), 0)

    def test_images_and_bilingual_publication(self):
        self.publish()
        for position in range(1, 6):
            self.upload(position)
        self.upload(6, 400)
        self.assertEqual(self.client.delete(self.public + "images/0/").status_code, 400)
        bad = self.client.post(self.public + "images/0/", {
            "image": SimpleUploadedFile("invalid.jpg", b"error"), "alt_it": "a", "alt_en": "b",
        })
        self.assertEqual(bad.status_code, 400)
        public = Client()
        response = public.get(self.public + "images/0/")
        self.assertEqual(response["Content-Type"], "image/jpeg")
        self.assertTrue(b"".join(response.streaming_content).startswith(b"\xff\xd8"))
        self.assertEqual(public.get(self.public).json()["title"], "Il mare")
        public.cookies["django_language"] = "en"
        data = public.get(self.public).json()
        self.assertEqual(data["title"], "The sea")
        self.assertEqual(data["images"][0]["alt"], "Sea")
        self.assertEqual(len(data["images"]), 6)
        self.assertEqual(len(data["slots"]), 28)
        self.assertEqual(len({s["wristband_color"] for s in data["slots"][:10]}), 10)
        self.assertEqual(data["slots"][0]["starts_at"], "2027-01-15T10:00+01:00")
        self.assertEqual(self.client.delete(self.staff).status_code, 400)

    def test_custom_hours_and_exceptions(self):
        self.publish(first_opening="16:00", last_closing="14:00", slot_minutes=120,
                     excluded_dates=["2027-01-16"], disabled_slots=["2027-01-15T18:00"])
        self.assertEqual(self.show.slots.count(), 3)
        for changes in ({"first_opening": "09:00"}, {"last_closing": "20:00"}, {"last_closing": "13:00"}):
            self.send(self.staff, {"changes": changes}, 400)
        self.assertEqual(self.show.slots.count(), 3)

    def test_validation(self):
        for changes in (
            {"artwork_count": -1}, {"slot_capacity": 50}, {"slot_minutes": 30},
            {"allow_extension": True}, {"categories": ["unknown"]}, {"artists": [None]},
            {"price_cents": 100}, {"start_date": "2027-01-19"}, {"disabled_slots": ["bad"]},
            {"excluded_dates": ["2027-02-29"]}, {"status": "published"}, {"slot_capacity": True},
        ):
            self.send(self.staff_path, details(**changes), 400)
        self.assertFalse(Exhibition.objects.exists())

    def test_overlapping_drafts_and_closed_days(self):
        self.publish()
        self.draft(details(start_date="2027-01-17", end_date="2027-01-19"))
        self.upload()
        self.send(self.staff, {"action": "publish"}, 400)
        self.send(self.staff, {"action": "publish", "changes": {
            "start_date": "2027-01-18", "end_date": "2027-01-18",
        }}, 400)
        self.send(self.staff, {"action": "publish", "changes": {"start_date": "2027-01-19"}})

    def test_states_archive_cutoff_and_private_history(self):
        self.publish()
        self.assertEqual(self.client.get(self.public).json()["state"], "scheduled")
        self.clock.return_value = timezone.make_aware(datetime(2027, 1, 15, 11))
        self.assertEqual(self.client.get(self.public).json()["state"], "ongoing")
        self.clock.return_value = timezone.make_aware(datetime(2029, 1, 17, 15))
        self.assertEqual(self.client.get(self.public).json()["state"], "finished")
        self.assertEqual(len(self.client.get(self.public_path + "?archive=1").json()["exhibitions"]), 1)
        self.clock.return_value += timedelta(days=1)
        self.assertEqual(self.client.get(self.public).status_code, 404)
        self.assertEqual(Client().get(self.public + "images/0/").status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.staff).status_code, 200)

    def test_free_tickets_and_preserved_prices(self):
        self.publish()
        group = reserve(self.people[0], self.slot.pk, 2, 1, 2)
        self.assertEqual(group.party_size, 5)
        self.assertEqual(group.total_cents, 3800)
        self.send(self.staff, {"changes": {"price_cents": 1700, "reduced_price_cents": 900}})
        group.refresh_from_db()
        self.assertEqual(group.total_cents, 3800)
        self.assertEqual(reserve(self.people[1], self.slot.pk, 2, 1, 2).total_cents, 4300)
        self.assertEqual(self.client.get(self.public).json()["slots"][0]["available"], 25)
        self.assertFalse(Notification.objects.exists())

    def test_capacity_reduction_cancels_latest_whole_party(self):
        self.publish()
        for user in self.people[:5]:
            reserve(user, self.slot.pk, 5)
        reserve(self.people[5], self.slot.pk, 0, 0, 2)
        latest = reserve(self.people[6], self.slot.pk, 5)
        data = {"changes": {"slot_capacity": 30}, "reason": "Capienza ridotta"}
        impact = self.send(self.staff, data | {"preview": True})["impact"]
        self.assertEqual(impact["cancelled_bookings"], 1)
        self.assertEqual(impact["cancelled_visitors"], 5)
        self.assertFalse(Notification.objects.exists())
        self.send(self.staff, data | {"confirmation": impact["confirmation"]})
        latest.refresh_from_db()
        self.assertIsNotNone(latest.cancelled_at)
        self.assertEqual(Booking.objects.filter(cancelled_at=None).count(), 6)
        self.assertEqual(self.client.get(self.public).json()["slots"][0]["available"], 3)
        self.assertEqual(Notification.objects.get().booking_id, latest.pk)

    def test_changed_impact_requires_new_confirmation(self):
        self.publish()
        for user in self.people[:6]:
            reserve(user, self.slot.pk, 5)
        reserve(self.people[6], self.slot.pk, 2)
        data = {"changes": {"slot_capacity": 30}, "reason": "Cambio capienza"}
        first = self.send(self.staff, data, 409)["impact"]
        reserve(self.people[7], self.slot.pk, 2)
        result = self.send(self.staff, data | {"confirmation": first["confirmation"]}, 409)
        self.assertEqual(result["impact"]["cancelled_bookings"], 2)
        self.assertFalse(Booking.objects.exclude(cancelled_at=None).exists())
        self.assertFalse(Notification.objects.exists())

    def test_shortening_show_notifies_only_affected_visitors(self):
        self.publish()
        first = reserve(self.people[0], self.slot.pk, 2)
        last = reserve(self.people[1], self.show.slots.last().pk, 4)
        self.confirm({"changes": {"end_date": "2027-01-16"}})
        first.refresh_from_db()
        last.refresh_from_db()
        self.assertIsNone(first.cancelled_at)
        self.assertIsNotNone(last.cancelled_at)
        self.assertFalse(last.slot.active)
        notice = Notification.objects.get()
        self.client.force_login(self.people[0])
        self.assertEqual(self.client.get(self.notices_path).json()["notifications"], [])
        url = self.notices_path + f"{notice.pk}/read/"
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.people[1])
        profile = "/api/accounts/profile/"
        self.assertEqual(self.client.get(profile).json()["unread_notifications"], 1)
        entry = self.client.get(self.notices_path).json()["notifications"][0]
        self.assertEqual(entry["kind"], "slot_removed")
        self.assertEqual(entry["booking_code"], str(last.booking_code))
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(self.client.get(profile).json()["unread_notifications"], 0)

    def test_disabling_next_slot_changes_exit_time(self):
        self.publish(slot_capacity=30, allow_extension=True)
        booking = reserve(self.people[0], self.slot.pk, 2)
        self.confirm({"changes": {"disabled_slots": ["2027-01-15T11:00"]}})
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.exit_by, self.slot.ends_at)
        self.assertEqual(Notification.objects.get().kind, "schedule_updated")
        booking.refresh_from_db()
        self.assertIsNone(booking.cancelled_at)

    def test_cancellation_requires_head_and_reason(self):
        self.publish()
        reserve(self.people[0], self.slot.pk, 2)
        self.send(self.staff, {"action": "cancel"}, 403)
        self.client.force_login(self.head)
        self.send(self.staff, {"action": "cancel"}, 409)
        self.confirm({"action": "cancel"})
        self.assertFalse(self.show.slots.filter(active=True).exists())
        self.assertEqual(self.client.get(self.public).json()["state"], "cancelled")
        self.assertEqual(self.client.get(self.public_path).json()["exhibitions"][0]["state"], "cancelled")
        self.assertEqual(Notification.objects.get().kind, "exhibition_cancelled")
        self.assertEqual(self.client.delete(self.staff).status_code, 400)

    def test_failed_notification_rolls_back_changes(self):
        self.publish()
        reserve(self.people[0], self.slot.pk, 2)
        with patch("bookings.services.Notification.objects.bulk_create", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.confirm({"changes": {"start_date": "2027-01-16"}})
        self.show.refresh_from_db()
        self.assertEqual(self.show.start_date, date(2027, 1, 15))
        self.assertTrue(TimeSlot.objects.get(pk=self.slot.pk).active)
        self.assertIsNone(Booking.objects.get().cancelled_at)

    def test_suggestions_include_previous_group_and_filter_by_party_size(self):
        self.publish(
            end_date="2027-01-15", last_closing="13:00",
            slot_capacity=30, allow_extension=True,
        )
        first, second, third = self.show.slots.all()
        for user, size in zip(self.people[:3], (5, 5, 4)):
            reserve(user, first.pk, size)
        reserve(self.people[3], second.pk, 2)
        reserve(self.people[4], third.pk, 5)
        slots = self.client.get(self.public + "?group_size=2").json()["slots"]
        self.assertEqual([s["potential_visitors"] for s in slots], [14, 16, 7])
        self.assertEqual([s["suggested"] for s in slots], [False, False, True])
        self.assertEqual(self.client.get(self.public + "?group_size=6").status_code, 400)
        self.clock.return_value = first.starts_at + timedelta(minutes=10)
        slots = self.client.get(self.public).json()["slots"]
        self.assertEqual(slots[1]["potential_visitors"], 16)
        self.assertFalse(slots[0]["suggested"])

    def test_full_slot_and_active_group_are_protected(self):
        self.publish(slot_capacity=30, allow_extension=True)
        for visitor in self.people[:6]:
            reserve(visitor, self.slot.pk, 0, 0, 5)
        with self.assertRaises(ValidationError):
            reserve(self.people[6], self.slot.pk, 1)
        self.assertEqual(self.client.get(self.public).json()["slots"][0]["available"], 0)
        self.clock.return_value = self.slot.starts_at + timedelta(minutes=10)
        self.send(self.staff, {"changes": {"slot_capacity": 40}}, 400)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.capacity, 30)
        self.assertFalse(Notification.objects.exists())

    def test_normal_admin_cannot_cancel_by_removing_every_turn(self):
        self.publish()
        self.send(self.staff, {"changes": {
            "excluded_dates": ["2027-01-15", "2027-01-16", "2027-01-17"]
        }}, 400)
        self.assertEqual(self.show.slots.filter(active=True).count(), 28)

    def test_capacity_increase_removes_extension_and_notifies(self):
        self.publish(slot_capacity=30, allow_extension=True)
        reserve(self.people[0], self.slot.pk, 2)
        impact = self.confirm({"changes": {"slot_capacity": 35}})
        self.assertEqual(impact["notifications"], 1)
        self.assertEqual(impact["cancelled_bookings"], 0)
        self.show.refresh_from_db()
        self.assertFalse(self.show.allow_extension)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.exit_by, self.slot.ends_at)
        self.assertEqual(self.slot.capacity, 35)

    def test_suggestions_for_selected_day_exclude_incomplete_groups(self):
        self.publish(slot_capacity=30)
        for visitor, size in zip(self.people, (5, 5, 5, 5, 5, 3)):
            reserve(visitor, self.slot.pk, size)
        url = self.public + "?date=2027-01-15&group_size=3"
        slots = self.client.get(url).json()["slots"]
        self.assertEqual(len(slots), 10)
        self.assertEqual(slots[0]["available"], 2)
        self.assertFalse(slots[0]["suggested"])
        self.assertTrue(all(slot["suggested"] for slot in slots[1:]))
        self.assertEqual(self.client.get(self.public + "?date=2027-01-16").json()["slots"][0]["available"], 30)
        self.assertEqual(self.client.get(self.public + "?date=invalid").status_code, 400)
