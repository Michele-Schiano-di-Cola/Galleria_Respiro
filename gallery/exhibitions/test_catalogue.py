from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Exhibition, TimeSlot
from .schedule import archive_cutoff


class CatalogueTests(TestCase):
    def setUp(self):
        self.now = timezone.localtime()
        self.catalogue = reverse("catalogue")

    def create_show(self, title, start, status="published"):
        end = start + timedelta(hours=1)
        show = Exhibition.objects.create(
            artists=["Ada", "Grace"], status=status, start_date=start.date(), end_date=end.date(),
            price_cents=1250, reduced_price_cents=650, allow_extension=True,
        )
        for language in ("it", "en"):
            show.translations.create(
                language=language, title=f"{title}-{language}", theme="Colour", description="Exhibition text",
            )
        TimeSlot.objects.create(
            exhibition=show, starts_at=start, ends_at=end, exit_by=end,
            capacity=30, letter="A", wristband_color="blue",
        )
        return show

    def detail(self, show):
        return self.client.get(reverse("exhibition_detail", args=[show.pk]))

    def test_filters_and_order(self):
        past = self.create_show("Past", self.now - timedelta(days=2))
        current = self.create_show("Current", self.now - timedelta(minutes=10))
        upcoming = self.create_show("Upcoming", self.now + timedelta(days=1))
        for selection, expected in (
            ("all", [current, upcoming, past]), ("current", [current]),
            ("upcoming", [upcoming]), ("past", [past]),
        ):
            response = self.client.get(self.catalogue, {"filter": selection})
            self.assertEqual(response.context["shows"], expected)
            self.assertContains(response, 'aria-current="page"', count=1)
        self.assertNotContains(self.detail(past), "Prenota la visita")
        self.assertContains(self.detail(current), "Nessun turno disponibile online")

    def test_archive_limit_and_unpublished(self):
        cutoff = archive_cutoff(self.now.date())
        start = self.now.replace(year=cutoff.year, month=cutoff.month, day=cutoff.day, hour=12)
        retained = self.create_show("Retained", start)
        hidden = [
            self.create_show("Expired", start - timedelta(days=1)),
            self.create_show("Draft", self.now + timedelta(days=2), "draft"),
            self.create_show("Cancelled", self.now + timedelta(days=3), "cancelled"),
        ]
        self.assertEqual(self.client.get(self.catalogue).context["shows"], [retained])
        for show in hidden:
            self.assertEqual(self.detail(show).status_code, 404)

    def test_navigation_and_first_available_day(self):
        start = self.now + timedelta(days=1)
        show = self.create_show("Glass", start)
        link = reverse("exhibition_detail", args=[show.pk])
        for page in ("home", "plan_visit", "catalogue"):
            self.assertContains(self.client.get(reverse(page)), f'href="{link}"')
        empty = self.client.get(self.catalogue, {"filter": "current"})
        self.assertContains(empty, "La prossima mostra, Glass-it")
        self.client.post(reverse("set_language"), {"language": "en"})
        detail = self.detail(show)
        self.assertContains(detail, "Glass-en")
        self.assertContains(detail, "1 hour")
        self.assertContains(detail, "following slot")
        self.assertContains(detail, f'?show={show.pk}&amp;day={start.date().isoformat()}')
        self.assertNotContains(detail, 'id="viewer"')

    def test_single_cover_and_image_order(self):
        show = self.create_show("Glass", self.now + timedelta(days=1))
        show.images.create(position=0, image="cover.jpg", alt_it="Copertina", alt_en="Cover")
        response = self.detail(show)
        self.assertContains(response, 'id="viewer"')
        self.assertNotContains(response, "data-move")
        show.images.create(position=3, image="room.jpg", alt_it="Sala", alt_en="Room")
        response = self.detail(show)
        self.assertContains(response, 'class="pager"')
        self.assertEqual([photo["position"] for photo in response.context["photos"]], [0, 3])
