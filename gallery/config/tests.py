from django.conf import settings
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase
from django.urls import reverse


class EnvironmentTests(SimpleTestCase):
    def test_first_visit_uses_italian_regardless_of_browser_language(self):
        response = self.client.get(reverse("home"), HTTP_ACCEPT_LANGUAGE="en-US")
        self.assertEqual(response.headers["Content-Language"], "it")
        self.assertContains(response, "Napoli, Italia")

    def test_language_preference_survives_navigation(self):
        for language, city in [("en", "Naples, Italy"), ("it", "Napoli, Italia")]:
            response = self.client.post(
                reverse("set_language"),
                {"language": language, "next": "/?day=1"},
                follow=True,
            )
            self.assertEqual(response.redirect_chain, [("/?day=1", 302)])
            self.assertContains(response, city)
            login = self.client.get(reverse("admin:login"))
            self.assertEqual(login.headers["Content-Language"], language)

    def test_unsupported_preference_falls_back_to_italian(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "fr"
        response = self.client.get(reverse("home"))
        self.assertEqual(response.headers["Content-Language"], "it")

    def test_local_settings(self):
        self.assertEqual(settings.TIME_ZONE, "Europe/Rome")
        self.assertTrue(settings.USE_TZ)
        self.assertIsNotNone(finders.find("css/base.css"))
        self.assertEqual(settings.DATABASES["default"]["OPTIONS"]["transaction_mode"], "IMMEDIATE")
