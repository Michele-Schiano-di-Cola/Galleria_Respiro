from datetime import timedelta
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from . import services
from .models import Notification
from .tests import exhibition, slot


class VisitorAreaTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.enterContext(patch("django.utils.timezone.now", return_value=self.now))
        self.start = timezone.localtime(self.now + timedelta(days=3)).replace(hour=10, minute=0)
        self.show = exhibition(self.start)
        self.turn = slot(self.show, self.start)
        self.user = User.objects.create_user("visitor@example.test", first_name="Ada", last_name="Rossi")
        self.other = User.objects.create_user("other@example.test")
        self.client.force_login(self.user)
        self.url = reverse("visits")

    def test_owner_only_and_deadline(self):
        booking = services.reserve(self.user, self.turn.pk, 1, 1)
        other = services.reserve(self.other, self.turn.pk, 1)
        page = self.client.get(self.url)
        self.assertTemplateUsed(page, "bookings/profile.html")
        self.assertContains(page, f"?ticket={booking.booking_code}")
        self.assertContains(page, f"?edit={booking.booking_code}")
        self.assertNotContains(page, str(other.booking_code))
        self.assertContains(page, "23 €")
        self.assertIn("no-store", page.headers["Cache-Control"])
        with patch("django.utils.timezone.now", return_value=self.start - timedelta(minutes=59)):
            page = self.client.get(self.url)
            self.assertContains(page, f"?ticket={booking.booking_code}")
            self.assertNotContains(page, "?edit=")
            self.assertNotContains(page, 'data-action="cancel"')

    def test_history_after_cancellation(self):
        booking = services.reserve(self.user, self.turn.pk, 2)
        response = self.client.delete(reverse("records:detail", args=[booking.booking_code]), {}, content_type="application/json")
        self.assertEqual(response.status_code, 200)
        self.assertContains(self.client.get(self.url), "Non hai visite in programma")
        history = self.client.get(self.url, {"tab": "history"})
        self.assertContains(history, "Annullata da te")
        self.assertNotContains(history, "?ticket=")
        self.assertNotContains(history, "?edit=")
        self.assertEqual(self.turn.bookings.filter(cancelled_at=None).count(), 0)

    def test_notifications_and_price_information(self):
        booking = services.reserve(self.user, self.turn.pk, 2)
        other = services.reserve(self.other, self.turn.pk, 1)
        notice = Notification.objects.create(booking=booking, kind="schedule_updated", reason="Nuova uscita")
        Notification.objects.create(booking=other, kind="schedule_updated", reason="Messaggio privato")
        self.show.price_cents = 1700
        self.show.save()
        page = self.client.get(self.url, {"tab": "notifications"})
        self.assertEqual(page.context["unread"], 1)
        self.assertContains(page, "Nuova uscita")
        self.assertContains(page, "tariffe originali")
        self.assertContains(page, f"?ticket={booking.booking_code}")
        self.assertNotContains(page, "Messaggio privato")
        self.client.post(reverse("bookings:mark_read", args=[notice.pk]))
        page = self.client.get(self.url, {"tab": "notifications"})
        self.assertEqual(page.context["unread"], 0)
        self.assertNotContains(page, "data-read=")

    def test_profile_language_and_staff_separation(self):
        self.client.cookies["django_language"] = "en"
        page = self.client.get(self.url, {"tab": "settings"})
        self.assertContains(page, "Personal details")
        self.assertContains(page, "readonly")
        self.assertContains(page, self.user.email)
        self.assertNotContains(page, self.other.email)
        self.client.force_login(User.objects.create_user("staff@example.test", is_staff=True))
        staff = self.client.get(self.url, {"tab": "settings"})
        self.assertTemplateUsed(staff, "bookings/visits.html")
        self.assertTemplateNotUsed(staff, "bookings/profile.html")
