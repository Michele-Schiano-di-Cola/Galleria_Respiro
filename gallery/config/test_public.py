from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from exhibitions.models import Exhibition, TimeSlot


class PublicPagesTests(TestCase):
    def setUp(self):
        self.start = timezone.localtime().replace(hour=10, minute=0) + timedelta(days=3)
        self.show = Exhibition.objects.create(
            artists=["Ada", "Grace"], status="published", start_date=self.start.date(),
            end_date=self.start.date() + timedelta(days=1), price_cents=1250, reduced_price_cents=800,
        )
        self.show.translations.create(language="it", title="Luce")
        self.show.translations.create(language="en", title="Light")
        self.slot = TimeSlot.objects.create(
            exhibition=self.show, starts_at=self.start, ends_at=self.start + timedelta(hours=1),
            exit_by=self.start + timedelta(hours=1), capacity=30, letter="A", wristband_color="blue",
        )

    def test_programme(self):
        response = self.client.get(reverse("home"))
        self.assertContains(response, "Luce")
        self.assertContains(response, "Ada e Grace")
        self.assertNotContains(response, 'class="controls"')
        self.client.post(reverse("set_language"), {"language": "en"})
        self.assertContains(self.client.get(reverse("gallery")), "The gallery")
        self.assertContains(self.client.get(reverse("home")), "Ada and Grace")
        plan = self.client.get(reverse("plan_visit"))
        self.assertContains(plan, "Light")
        self.assertContains(plan, "12.5")
        self.assertContains(plan, self.start.date().isoformat())
        self.assertNotContains(plan, self.show.end_date.isoformat())

    def test_hidden_exhibitions(self):
        for status in ("draft", "cancelled"):
            self.show.status = status
            self.show.save()
            for page in ("home", "plan_visit"):
                self.assertNotContains(self.client.get(reverse(page)), "Luce")

    def test_sales_closed(self):
        now = timezone.now()
        TimeSlot.objects.update(starts_at=now + timedelta(minutes=45))
        self.assertContains(self.client.get(reverse("plan_visit")), "Nessun turno disponibile")
        TimeSlot.objects.update(active=False)
        self.assertNotContains(self.client.get(reverse("plan_visit")), "Luce")
