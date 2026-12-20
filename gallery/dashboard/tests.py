from datetime import datetime, timedelta
from unittest.mock import patch

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking, Movement
from bookings.services import record_movement
from exhibitions.models import Exhibition, ExhibitionTranslation, TimeSlot

from . import queries


class DashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_user("admin@example.org", is_staff=True)
        cls.head = User.objects.create_superuser("head@example.org", "Sample-Secret-973")
        cls.visitor = User.objects.create_user("visitor@example.org")

    def setUp(self):
        self.now = timezone.make_aware(datetime(2027, 2, 9, 12, 50))
        self.enterContext(patch("django.utils.timezone.now", return_value=self.now))
        self.client.force_login(self.admin)
        self.show = self.create_show("Luce", self.now)
        self.slot = self.create_slot(self.show, -50)

    def create_show(self, title, when):
        show = Exhibition.objects.create(
            status="published", start_date=when.date(), end_date=when.date(),
            price_cents=1500, reduced_price_cents=800,
        )
        for language in ("it", "en"):
            ExhibitionTranslation.objects.create(exhibition=show, language=language, title=title)
        return show

    def create_slot(self, show, offset, extended=False):
        start = self.now + timedelta(minutes=offset)
        return TimeSlot.objects.create(
            exhibition=show, starts_at=start, ends_at=start + timedelta(hours=1),
            exit_by=start + timedelta(hours=2 if extended else 1), capacity=30,
            letter="A", wristband_color="blue",
        )

    def book(self, turn, full=1, **fields):
        return Booking.objects.create(
            slot=turn, full_count=full, unit_price_cents=1500, reduced_price_cents=800, **fields
        )

    def test_staff_access_and_empty_reports(self):
        self.assertContains(self.client.get("/dashboard/"), 'class="lock"')
        self.assertEqual(self.client.get("/api/dashboard/live/").json()["present"], 0)
        data = self.client.get("/api/dashboard/statistics/").json()["results"][0]
        self.assertEqual(data["metrics"]["visitors"], 0)
        self.assertIsNone(data["metrics"]["absence_rate"])
        self.assertNotIn("revenue", data["metrics"])

    def test_head_only_finance_including_exports(self):
        for url in ("/dashboard/finance/", "/api/dashboard/finance/", "/api/dashboard/finance/csv/",
                    "/api/dashboard/finance/pdf/"):
            with self.subTest(url=url):
                self.client.force_login(self.admin)
                response = self.client.get(url, {"financial": "false"})
                self.assertEqual(response.status_code, 403)
                if url == "/dashboard/finance/":
                    self.assertContains(response, "Non hai accesso", status_code=403)
                self.client.force_login(self.head)
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_no_access_for_visitors_and_anonymous(self):
        for authenticated in (True, False):
            if authenticated:
                self.client.force_login(self.visitor)
            else:
                self.client.logout()
            for url in ("/dashboard/", "/dashboard/statistics/", "/dashboard/finance/",
                        "/api/dashboard/live/", "/api/dashboard/statistics/",
                        "/api/dashboard/statistics/csv/", "/api/dashboard/statistics/pdf/",
                        "/api/dashboard/finance/"):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_live_threshold_and_all_alerts(self):
        previous = self.create_slot(self.show, -110, True)
        older = self.create_slot(self.show, -170)
        upcoming = self.create_slot(self.show, 10)
        self.book(upcoming, 4)
        self.book(upcoming, 1, cancelled_at=self.now)
        for turn, count in [(previous, 25), (self.slot, 30), (older, 1)]:
            for index in range(0, count, 5):
                size = min(count - index, 5)
                booking = self.book(turn, size)
                Movement.objects.create(booking=booking, direction="entry", people=size)
        Movement.objects.create(booking=self.slot.bookings.first(), direction="exit", people=2)
        data = self.client.get("/api/dashboard/live/").json()
        self.assertEqual(data["present"], 54)
        self.assertEqual(data["admissions"], 56)
        self.assertEqual(data["overdue"], 1)
        self.assertEqual(data["extended"], 25)
        self.assertEqual(data["regular"], 28)
        self.assertEqual(data["expected"], 4)
        self.assertEqual(data["bands"][0]["late_minutes"], 110)
        current = next(row for row in data["bands"] if row["state"] == "regular")
        self.assertEqual((current["entries"], current["exits"], current["inside"]), (30, 2, 28))
        self.assertEqual((current["label"], current["capacity"]), ("A  /  Blu", 30))
        self.assertCountEqual(data["alerts"], ["late", "capacity", "soon"])

    def test_previous_day_overdue_is_still_counted(self):
        old = self.create_slot(self.show, -1490)
        Movement.objects.create(booking=self.book(old), direction="entry", people=1)
        data = queries.live("it")
        self.assertEqual((data["admissions"], data["overdue"]), (0, 1))

    def test_statistics_separate_future_current_and_completed_slots(self):
        turn = self.create_slot(self.show, -110)
        upcoming = self.create_slot(self.show, 10)
        group = self.book(turn, 4, user=self.visitor)
        Movement.objects.create(booking=group, direction="entry", people=1)
        Movement.objects.create(booking=group, direction="entry", people=2)
        Movement.objects.create(booking=group, direction="exit", people=3)
        self.book(self.slot, 2, guest_name="Guest")
        self.book(upcoming, 3, guest_name="Guest")
        self.book(turn, 4, cancelled_at=self.now)
        data = queries.report({}, "it")["results"][0]
        self.assertEqual(data["metrics"], {
            "days": 1, "visitors": 3, "daily_average": 3, "booking_rate": 10,
            "occupancy_rate": 5, "absence_rate": 25, "digital_rate": 33.33,
        })
        self.assertEqual(data["channels"], {"online": 1, "onsite": 2})
        self.assertEqual(data["daily"], {"2027-02-09": 3})

    def test_two_exhibitions_and_filters(self):
        second = self.create_show("Ombra", self.now - timedelta(days=2))
        past = self.create_slot(second, -2930)
        Movement.objects.create(booking=self.book(past), direction="entry", people=1)
        path = "/api/dashboard/statistics/"
        params = {"show": self.show.pk, "compare": second.pk}
        result = self.client.get(path, params).json()["results"]
        self.assertEqual([x["metrics"]["visitors"] for x in result], [0, 1])
        for preset in ("7", "30", "month", "year"):
            self.assertEqual(queries.report({"period": preset}, "it")["results"][0]["metrics"]["visitors"], 1)
        filtered = self.client.get(path, params | {"period": "today"}).json()["results"]
        self.assertEqual(filtered[1]["metrics"]["visitors"], 0)
        for invalid in ({"period": "custom"}, {"period": "bad"}, {"show": 99999},
                        {"compare": second.pk}, {"show": self.show.pk, "compare": self.show.pk}):
            self.assertEqual(self.client.get(path, invalid).status_code, 400)

    def test_exports_match_filters_and_hide_finance(self):
        self.book(self.slot, 3)
        url = "/api/dashboard/statistics/"
        params = {"period": "custom", "start": "2027-02-09", "end": "2027-02-09", "financial": "1"}
        text = self.client.get(url + "csv/", params).content.decode("utf-8-sig")
        self.assertIn("09/02/2027", text)
        self.assertIn("10,00%", text)
        self.assertNotIn("Incassi", text)
        self.assertNotIn("€", text)
        self.assertTrue(self.client.get(url + "pdf/", params).content.startswith(b"%PDF"))

    def test_method_is_required_and_frozen_after_first_admission(self):
        group = self.book(self.slot, 2)
        url = f"/api/staff/bookings/{group.booking_code}/movements/"
        data = {"direction": "entry", "people": 1, "payment_verified": True}
        for method in (None, "free", "transfer"):
            response = self.client.post(url, data | {"payment_method": method}, content_type="application/json")
            self.assertEqual(response.status_code, 400)
        for method in ("card", "cash"):
            response = self.client.post(url, data | {"payment_method": method}, content_type="application/json")
            self.assertEqual(response.status_code, 200)
        group.refresh_from_db()
        self.assertEqual(group.payment_method, "card")
        metrics = queries.report({}, "it", True)["results"][0]
        self.assertEqual(metrics["methods"], {"card": 3000})
        self.assertEqual(metrics["metrics"]["average_revenue"], 1500)

    def test_free_legacy_and_potential_revenue(self):
        group = self.book(self.slot, 0, free_count=1)
        record_movement(self.admin, group.booking_code, "entry", 1, True)
        group.refresh_from_db()
        self.assertEqual(group.payment_method, "free")
        self.book(self.slot, 1, reduced_count=1, payment_verified_at=self.now)
        future = self.create_slot(self.show, 70)
        self.book(future, 2, reduced_count=1)
        self.book(future, 5, cancelled_at=self.now)
        self.client.force_login(self.head)
        data = self.client.get("/api/dashboard/finance/").json()["results"][0]
        self.assertEqual(data["metrics"]["revenue"], 2300)
        self.assertEqual(data["metrics"]["potential"], 3800)
        self.assertEqual(data["metrics"]["free"], 1)
        self.assertEqual(data["methods"]["unknown"], 2300)
        self.assertEqual(data["daily"], {"2027-02-09": 2300})

    def test_staff_pages_and_localized_reports(self):
        overview = self.client.get("/dashboard/")
        self.assertContains(overview, 'id="slot-details"')
        self.assertContains(overview, 'href="/dashboard/statistics/"')
        self.assertNotContains(overview, "chart.umd.js")
        report = self.client.get("/dashboard/statistics/")
        self.assertContains(report, 'id="compare"')
        self.assertContains(report, 'data-pdf="/api/dashboard/statistics/pdf/"')
        self.assertNotContains(report, "/api/dashboard/finance/")
        self.client.force_login(self.head)
        self.client.cookies["django_language"] = "en"
        finance = self.client.get("/dashboard/finance/")
        self.assertContains(finance, "Financial analysis")
        self.assertContains(finance, 'data-csv="/api/dashboard/finance/csv/"')
        self.assertNotContains(finance, 'id="compare"')
        self.assertNotContains(finance, 'class="lock"')

    def test_live_between_exhibitions(self):
        tomorrow = self.now + timedelta(days=1)
        self.show.start_date = self.show.end_date = tomorrow.date()
        self.show.save()
        self.slot.delete()
        self.create_slot(self.show, 1440)
        data = self.client.get("/api/dashboard/live/").json()
        self.assertIsNone(data["current"])
        self.assertIsNone(data["cover"])
        self.assertEqual(data["following"], "Luce")
        self.assertEqual(data["opening"], tomorrow.date().isoformat())
        self.assertEqual(data["bands"][0]["state"], "next")
