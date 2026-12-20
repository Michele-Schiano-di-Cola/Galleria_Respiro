from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from exhibitions.models import Exhibition, ExhibitionTranslation, TimeSlot

from . import queries, services
from .models import Booking, Movement, Notification

User = get_user_model()
PUBLIC = "/api/bookings/"
STAFF = "/api/staff/bookings/"


def exhibition(start):
    show = Exhibition.objects.create(
        status="published", start_date=start.date(), end_date=start.date(),
        price_cents=1500, reduced_price_cents=800, allow_extension=True,
    )
    for language, title in (("it", "Il mare"), ("en", "The sea")):
        ExhibitionTranslation.objects.create(exhibition=show, language=language, title=title)
    return show


def slot(show, start):
    return TimeSlot.objects.create(
        exhibition=show, starts_at=start, ends_at=start + timedelta(hours=1),
        exit_by=start + timedelta(hours=2), capacity=30, wristband_color="blue", letter="A",
    )


def tickets(turn, count=1):
    return {"slot_id": turn.pk, "terms_accepted": True, "full_count": count}


def fill(turn, total):
    for index in range(0, total, 5):
        Booking.objects.create(
            guest_name=f"Guest {index}", slot=turn, full_count=min(5, total-index),
            unit_price_cents=1500, reduced_price_cents=800,
        )


class BookingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.start = timezone.make_aware(datetime(2028, 2, 15, 11))
        cls.show = exhibition(cls.start)
        cls.first = slot(cls.show, cls.start)
        cls.second = slot(cls.show, cls.start + timedelta(hours=1))
        cls.user = User.objects.create_user("test@example.org", first_name="Ada", last_name="Verdi")
        cls.other = User.objects.create_user("other@example.org")
        cls.admin = User.objects.create_user("admin@example.org", is_staff=True)

    def setUp(self):
        self.clock = self.enterContext(patch("django.utils.timezone.now"))
        self.clock.return_value = self.start - timedelta(hours=3)
        self.client.force_login(self.user)

    def send(self, path, data, status=200, method="post"):
        response = getattr(self.client, method)(path, data, content_type="application/json")
        self.assertEqual(response.status_code, status, response.content[:400])
        return response.json()

    def create(self, **fields):
        data = self.send(PUBLIC, tickets(self.first) | fields, 201)
        self.code = data["booking_code"]
        self.detail = PUBLIC + self.code + "/"
        self.staff = STAFF + self.code + "/"
        return data

    def move(self, direction, people, status=200, payment=True):
        return self.send(self.staff + "movements/", {
            "people": people, "direction": direction, "payment_verified": payment, "payment_method": "card",
        }, status)

    def test_reception_is_private_and_localized(self):
        path = "/api/staff/reception/"
        self.assertEqual(Client().get(path).status_code, 401)
        self.assertEqual(self.client.get(path).status_code, 403)
        self.create(full_count=3)
        self.client.force_login(self.admin)
        self.client.cookies["django_language"] = "en"
        self.assertContains(self.client.get("/visits/"), "Create visitor booking")
        self.assertEqual(self.client.get(path, {"slot": "-1"}).status_code, 400)
        self.assertIsNone(self.client.get(path).json()["current"])
        self.clock.return_value = self.start
        data = self.client.get(path).json()
        self.assertEqual(data["summary"]["current"], "The sea")
        self.assertEqual(data["current"]["available"], 27)
        self.assertEqual(data["current"]["price_cents"], 1500)
        self.assertTrue(data["bookings"][0]["can_enter"])
        self.assertEqual(len(data["slots"]), 2)

    def test_reception_keeps_overdue_visitors_until_exit(self):
        path = "/api/staff/reception/"
        self.create(full_count=3)
        self.client.force_login(self.admin)
        self.clock.return_value = self.start
        self.move("entry", 2)
        data = self.client.get(path).json()
        self.assertEqual(data["bookings"][0]["payment_method"], "card")
        self.assertEqual(data["summary"]["admissions"], 2)
        self.assertTrue(data["bookings"][0]["can_enter"])
        self.clock.return_value = self.first.ends_at
        data = self.client.get(path).json()
        self.assertFalse(data["bookings"][0]["can_enter"])
        self.assertEqual(data["summary"]["extended"], 2)
        self.assertEqual(data["current"]["slot_id"], self.second.pk)
        self.clock.return_value = self.start + timedelta(days=1)
        data = self.client.get(path).json()
        self.assertEqual(data["summary"]["overdue"], 2)
        self.assertEqual(data["summary"]["admissions"], 0)
        self.assertEqual(data["bookings"][0]["state"], "overdue")
        self.move("exit", 2)
        self.assertFalse(self.client.get(path).json()["bookings"])
        self.assertEqual(self.client.get(path, {"slot": self.first.pk}).json()["bookings"][0]["state"], "completed")
        self.client.force_login(self.user)
        self.assertNotIn("payment_method", self.client.get(self.detail).json())

    def test_stale_partial_entry_or_exit_is_rejected(self):
        self.create(full_count=4)
        self.client.force_login(self.admin)
        self.clock.return_value = self.start
        expected = dict(slot_id=self.first.pk, full_count=4, free_count=0, reduced_count=0, entered=0, exited=0)
        path = self.staff + "movements/"
        for direction in ("entry", "exit"):
            payload = dict(direction=direction, people=2 if direction == "entry" else 1,
                           payment_verified=True, payment_method="cash", expected=expected)
            self.send(path, payload)
            self.assertEqual(self.send(path, payload, 409)["error"], "booking_changed")
            expected["entered"] = 2
        self.assertEqual(queries.occupancy(), 1)
        self.assertEqual(Movement.objects.count(), 2)

    def test_management_page_is_staff_only_and_localized(self):
        path = "/dashboard/bookings/"
        self.assertEqual(Client().get(path).status_code, 403)
        self.assertEqual(self.client.get(path).status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get("/dashboard/"), path)
        self.assertContains(self.client.get(path), "Crea prenotazione visitatore")
        self.client.cookies["django_language"] = "en"
        self.assertContains(self.client.get(path), "Create visitor booking")

    def test_staff_list_pagination_and_combined_filters(self):
        self.create()
        for index in range(10):
            services.reserve(self.admin, self.second.pk, 1, guest_name=f"Guest {index}")
        self.client.force_login(self.admin)
        first = self.client.get(STAFF, {"page": 1, "state": "confirmed"}).json()
        self.assertEqual((first["count"], first["pages"], len(first["bookings"])), (11, 2, 8))
        self.assertEqual(first["bookings"][0]["booking_code"], self.code)
        self.assertNotIn("price_cents", first["bookings"][0])
        last = self.client.get(STAFF, {"page": 2}).json()
        self.assertEqual(len(last["bookings"]), 3)
        self.assertEqual(len(self.client.get(STAFF).json()["bookings"]), 11)
        filters = {"page": 1, "exhibition": self.show.pk, "date": "2028-02-15", "slot": self.first.pk}
        for term in ("Ada Verdi", self.code[:8].upper(), self.code):
            response = self.client.get(STAFF, filters | {"q": term}).json()
            self.assertEqual(response["count"], 1)
        self.assertEqual(self.client.get(STAFF, {"page": 1, "state": "missing"}).status_code, 400)

    def test_staff_filters_track_actual_movements(self):
        self.create(full_count=2)
        self.client.force_login(self.admin)

        def check(state):
            data = self.client.get(STAFF, {"page": 1, "state": state}).json()
            self.assertEqual(data["count"], 1)
            self.assertEqual(data["bookings"][0]["state"], state)

        check("confirmed")
        self.clock.return_value = self.start
        check("in_progress")
        self.move("entry", 1)
        check("checked_in")
        self.clock.return_value = self.start + timedelta(hours=2)
        check("overdue")
        self.move("exit", 1)
        check("completed")

    def test_staff_filters_distinguish_cancellations_and_absences(self):
        self.create()
        services.cancel(self.user, self.code)
        guest = services.reserve(self.admin, self.first.pk, 2, guest_name="Guest")
        services.cancel(self.admin, guest.booking_code, "Closed")
        services.reserve(self.admin, self.second.pk, 1, guest_name="Absent")
        self.client.force_login(self.admin)
        self.clock.return_value = self.start + timedelta(hours=3)
        for state in ("cancelled_by_gallery", "cancelled_by_visitor", "no_show"):
            result = self.client.get(STAFF, {"page": 1, "state": state}).json()
            self.assertEqual(result["count"], 1)
            self.assertEqual(result["bookings"][0]["state"], state)

    def test_booking_page_for_guest_visitor_and_staff(self):
        guest = Client().get("/book/")
        self.assertContains(guest, 'id="access"')
        self.assertContains(guest, f'data-show="{self.show.pk}"')
        self.assertNotContains(guest, self.user.email)
        visitor = self.client.get("/book/")
        self.assertNotContains(visitor, 'id="access"')
        self.assertEqual(visitor.context["booking_data"]["visitor"], "Ada Verdi")
        self.client.force_login(self.admin)
        self.assertRedirects(self.client.get("/book/"), "/dashboard/", fetch_redirect_response=False)

    def test_ticket_and_edit_are_private(self):
        self.create()
        ticket = "/book/?ticket=" + self.code
        edit = "/book/?edit=" + self.code
        self.assertEqual(self.client.get(ticket).context["booking_data"]["ticket"]["booking_code"], Booking.objects.get().booking_code)
        self.assertTrue(self.client.get(edit).context["booking_data"]["original"]["can_edit"])
        self.assertEqual(self.client.get("/book/").context["booking_data"]["active"], [self.show.pk])
        self.client.force_login(self.other)
        for url in (ticket, edit):
            self.assertEqual(self.client.get(url).status_code, 404)
            self.assertRedirects(Client().get(url), "/visits/", fetch_redirect_response=False)

    def test_booking_page_respects_cutoff_and_cancellation(self):
        self.create()
        self.clock.return_value = self.start - timedelta(minutes=59)
        self.assertRedirects(self.client.get("/book/?edit=" + self.code), "/visits/", fetch_redirect_response=False)
        self.clock.return_value = self.start - timedelta(hours=2)
        services.cancel(self.user, self.code)
        self.assertRedirects(self.client.get("/book/?ticket=" + self.code), "/visits/", fetch_redirect_response=False)

    def test_booking_rejects_stale_total(self):
        payload = tickets(self.first) | {"reduced_count": 1, "free_count": 1, "expected_total": 2300}
        Exhibition.objects.filter(pk=self.show.pk).update(price_cents=2000)
        self.assertEqual(self.send(PUBLIC, payload, 409)["error"], "price_changed")
        self.assertFalse(Booking.objects.exists())
        payload["expected_total"] = 2800
        self.assertEqual(self.send(PUBLIC, payload, 201)["total_cents"], 2800)

    def test_booking_session_and_permissions(self):
        self.assertEqual(Client().get(PUBLIC).status_code, 401)
        self.assertEqual(self.client.get(STAFF).status_code, 403)
        self.assertEqual(self.client.get("/api/staff/attendance/").status_code, 403)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        self.assertEqual(client.post(PUBLIC, tickets(self.first), content_type="application/json").status_code, 403)
        self.client.force_login(self.admin)
        self.send(PUBLIC, tickets(self.first), 403)
        self.send(STAFF, tickets(self.first), 400)
        self.assertContains(self.client.get("/admin/"), "Crea prenotazione visitatore")

    def test_only_one_booking_and_correct_total(self):
        row = self.create(full_count=2, reduced_count=1, free_count=2)
        self.assertEqual(row["total_cents"], 3800)
        self.assertEqual(row["party_size"], 5)
        self.assertEqual(row["state"], "confirmed")
        self.send(PUBLIC, tickets(self.second), 409)
        self.assertEqual(Booking.objects.count(), 1)

    def test_invalid_tickets_and_untrusted_fields(self):
        for fields in ({"full_count": True}, {"free_count": 5}, {"reduced_count": -1},
                       {"full_count": 0}, {"price_cents": 0}, {"guest_name": "Guest"},
                       {"terms_accepted": False}, {"terms_accepted": "true"}, {"user_id": 1}):
            self.send(PUBLIC, tickets(self.first) | fields, 400)
        self.assertFalse(Booking.objects.exists())

    def test_shared_one_hour_deadline(self):
        self.clock.return_value = self.start - timedelta(hours=1)
        self.create()
        self.client.force_login(self.other)
        self.clock.return_value += timedelta(seconds=1)
        self.send(PUBLIC, tickets(self.first), 400)
        first = self.client.get(f"/api/exhibitions/{self.show.pk}/").json()["slots"][0]
        self.assertFalse(first["online_open"])
        self.assertFalse(first["suggested"])
        self.assertEqual(first["available"], 29)
        self.client.force_login(self.user)
        self.clock.return_value = self.start - timedelta(hours=1)
        self.send(self.detail, {"free_count": 1}, method="patch")
        self.clock.return_value += timedelta(seconds=1)
        self.send(self.detail, {"full_count": 2}, 400, "patch")
        self.send(self.detail, {}, 400, "delete")
        row = self.client.get(self.detail).json()
        self.assertFalse(row["can_cancel"])
        self.assertFalse(row["can_edit"])
        self.assertIsNone(Booking.objects.get().cancelled_at)

    def test_move_requires_one_hour_before_destination(self):
        self.create(slot_id=self.second.pk)
        self.clock.return_value = self.start - timedelta(minutes=59, seconds=59)
        self.send(self.detail, {"slot_id": self.first.pk}, 400, "patch")
        self.assertEqual(Booking.objects.get().slot_id, self.second.pk)

    def test_original_rates_and_price_notice(self):
        self.create()
        self.show.price_cents = 2000
        self.show.reduced_price_cents = 900
        self.show.save()
        row = self.send(self.detail, {"full_count": 2, "reduced_count": 1, "slot_id": self.second.pk}, method="patch")
        self.assertEqual(row["total_cents"], 3800)
        self.assertEqual(row["slot_id"], self.second.pk)
        self.assertIn("tariffe originali", row["price_notice"])
        self.client.cookies["django_language"] = "en"
        self.assertIn("original rates", self.client.get(self.detail).json()["price_notice"])

    def test_update_excludes_own_party_and_refuses_other_exhibitions(self):
        self.create(full_count=5)
        fill(self.first, 25)
        fill(self.second, 30)
        self.send(self.detail, {"full_count": 3, "free_count": 2}, method="patch")
        self.send(self.detail, {"slot_id": self.second.pk}, 409, "patch")
        later = self.start + timedelta(days=1)
        other = slot(exhibition(later), later)
        self.send(self.detail, {"slot_id": other.pk}, 400, "patch")
        self.assertEqual(Booking.objects.get(user=self.user).slot_id, self.first.pk)

    def test_documents_and_cancellation(self):
        row = self.create()
        for language in ("it", "en"):
            self.client.cookies["django_language"] = language
            document = self.client.get(row["pdf"]).content
            self.assertTrue(document.startswith(b"%PDF"))
            self.assertIn(b"DMSans", document)
            self.assertNotIn(b"Times-Roman", document)
        self.assertTrue(self.client.get(row["qr"]).content.startswith(b"\x89PNG"))
        self.clock.return_value = self.start - timedelta(hours=1)
        self.assertEqual(self.send(self.detail, {}, method="delete")["state"], "cancelled_by_visitor")
        self.assertEqual(self.client.get(row["pdf"]).status_code, 410)
        self.send(PUBLIC, tickets(self.second), 201)

    def test_other_visitors_cannot_access_or_redeem_a_code(self):
        row = self.create()
        self.client.force_login(self.other)
        for url in (row["pdf"], row["qr"], self.detail):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.send(self.detail, {"full_count": 5}, 404, "patch")
        self.send(self.detail, {}, 404, "delete")
        self.move("entry", 1, 403)

    def test_walk_in_during_slot_and_search(self):
        self.client.force_login(self.admin)
        self.clock.return_value = self.start + timedelta(minutes=1)
        row = self.send(STAFF, tickets(self.first) | {"guest_name": "Anna Neri"}, 201)
        self.assertTrue(row["walk_in"])
        self.assertIsNone(Booking.objects.get().user_id)
        for term in ("Anna Neri", row["booking_code"]):
            result = self.client.get(STAFF, {"q": term, "slot": self.first.pk, "date": "2028-02-15"})
            self.assertEqual(len(result.json()["bookings"]), 1)
        self.clock.return_value = self.first.ends_at
        self.send(STAFF, tickets(self.first) | {"guest_name": "Anna Neri"}, 400)

    def test_staff_edits_send_notifications(self):
        self.create()
        self.client.force_login(self.admin)
        self.send(self.staff, {"full_count": 2}, 400, "patch")
        self.send(self.staff, {"full_count": 2, "reason": "Richiesta telefonica"}, method="patch")
        self.send(self.staff, {"reason": "Chiusura"}, method="delete")
        self.assertEqual(Notification.objects.count(), 2)
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.detail).json()["state"], "cancelled_by_gallery")
        notices = self.client.get("/api/accounts/notifications/").json()["notifications"]
        self.assertIn("cambiati", notices[1]["message"])

    def test_partial_movements_and_late_exit(self):
        self.create(full_count=4)
        self.client.force_login(self.admin)
        self.move("entry", 2, 400)
        self.clock.return_value = self.start
        self.move("entry", 2, 400, payment=False)
        self.assertEqual(self.move("entry", 2)["state"], "checked_in")
        self.move("exit", 3, 400)
        self.move("exit", 1)
        self.move("entry", 2)
        self.move("entry", 1, 400)
        self.assertEqual(queries.attendance()["in_slot"], 3)
        self.clock.return_value = self.first.ends_at
        self.assertEqual(queries.attendance()["extended"], 3)
        self.clock.return_value = self.first.exit_by
        self.assertEqual(queries.attendance()["overdue"], 3)
        self.assertEqual(self.move("exit", 3)["state"], "completed")
        self.assertEqual(queries.occupancy(), 0)
        stats = self.client.get("/api/staff/attendance/").json()
        self.assertEqual(stats["admissions_today"], 4)
        self.assertEqual(stats["checked_in_bookings_today"], 1)

    def test_no_show_and_history_cutoff(self):
        self.create()
        self.clock.return_value = self.first.ends_at
        self.assertEqual(self.client.get(self.detail).json()["state"], "no_show")
        self.assertEqual(queries.attendance()["no_show_bookings_today"], 1)
        self.clock.return_value = self.start.replace(year=2030)
        self.client.force_login(self.user)
        self.assertEqual(len(self.client.get(PUBLIC).json()["bookings"]), 1)
        self.clock.return_value += timedelta(days=1)
        self.assertEqual(self.client.get(self.detail).status_code, 404)

    def test_sixty_people_block_further_entry(self):
        self.create()
        self.clock.return_value = self.start
        self.client.force_login(self.admin)
        past = slot(self.show, self.start - timedelta(hours=1))
        earlier = slot(self.show, self.start - timedelta(hours=2))
        for turn in (past, earlier):
            fill(turn, 30)
            for booking in turn.bookings.all():
                Movement.objects.create(booking=booking, staff=self.admin, direction="entry", people=5)
        self.move("entry", 1, 409)
        self.assertEqual(queries.occupancy(), 60)

    def test_deleting_account_preserves_live_attendance(self):
        self.create()
        self.clock.return_value = self.start
        self.client.force_login(self.admin)
        self.move("entry", 1)
        self.client.delete(f"/api/accounts/staff/users/{self.user.pk}/")
        self.assertIsNone(Booking.objects.get().user_id)
        self.assertEqual(queries.occupancy(), 1)
        self.move("exit", 1)


class ConcurrentBookingTests(TransactionTestCase):
    def test_last_place_and_rebooking_after_cancellation(self):
        start = timezone.now() + timedelta(days=2)
        turn = slot(exhibition(start), start)
        fill(turn, 29)
        clients = [Client(), Client()]
        for index, client in enumerate(clients):
            client.force_login(User.objects.create_user(f"race{index}@example.org"))
        barrier = Barrier(2)

        def compete(client):
            try:
                barrier.wait(timeout=10)
                return client.post(PUBLIC, tickets(turn), content_type="application/json")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(compete, clients))
        codes = [response.status_code for response in responses]
        self.assertEqual(sorted(codes), [201, 409])
        self.assertEqual(sum(turn.bookings.values_list("party_size", flat=True)), 30)
        winner = codes.index(201)
        code = responses[winner].json()["booking_code"]
        self.assertEqual(clients[winner].delete(PUBLIC + code + "/").status_code, 200)
        retry = clients[1 - winner].post(PUBLIC, tickets(turn), content_type="application/json")
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(sum(turn.bookings.filter(cancelled_at=None).values_list("party_size", flat=True)), 30)
