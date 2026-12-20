from django.contrib.staticfiles import finders
from django.test import RequestFactory, SimpleTestCase, override_settings
from django.urls import reverse

from .preview import components


class ComponentTests(SimpleTestCase):
    def test_assets(self):
        for asset in (
            "css/variables.css", "css/layout.css", "css/components.css",
            "fonts/DMSans.ttf", "images/logo.svg", "images/logo-white.svg",
            "images/symbol-white.svg", "icons/chevron.svg", "js/api.js",
            "js/navigation.js", "js/components/dialog.js",
        ):
            with self.subTest(asset=asset):
                self.assertIsNotNone(finders.find(asset))

    def test_home(self):
        response = self.client.get(reverse("home"))
        self.assertTemplateUsed(response, "base_public.html")
        self.assertContains(response, 'aria-controls="site-menu"')
        self.assertContains(response, 'id="privacy"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')

    def test_staff_pagination(self):
        request = RequestFactory().get("/components/?staff=1&page=2")
        response = components(request)
        self.assertContains(response, "staff-header")
        self.assertContains(response, "staff=1&amp;page=3")
        self.assertNotContains(response, 'id="site-menu"')

    @override_settings(DEBUG=False)
    def test_missing_page(self):
        response = self.client.get("/not-a-real-route/")
        self.assertContains(response, "Galleria Respiro", status_code=404)
        self.assertTemplateUsed(response, "404.html")
