from django.test import TestCase
from django.urls import reverse

from accounts.models import User


class AccessPageTests(TestCase):
    def test_guest_navigation_and_language(self):
        self.assertContains(self.client.get("/"), reverse("accounts:sign_in"))
        self.assertRedirects(self.client.get(reverse("visits")), reverse("accounts:sign_in"))
        for route, mode, italian, english in (
            ("sign_in", "login", "Accedi", "Sign in"),
            ("sign_up", "register", "Registrati", "Register"),
            ("recover", "reset", "Recupera password", "Reset password"),
        ):
            for language, title in (("it", italian), ("en", english)):
                with self.subTest(route=route, language=language):
                    self.client.cookies["django_language"] = language
                    response = self.client.get(reverse("accounts:" + route))
                    self.assertTemplateUsed(response, "accounts/form.html")
                    self.assertContains(response, f'data-mode="{mode}"')
                    self.assertContains(response, f'<h1 tabindex="-1">{title}</h1>', html=True)
                    self.assertContains(response, 'name="csrfmiddlewaretoken"')
                    self.assertIn("no-store", response.headers["Cache-Control"])

    def test_authenticated_redirects(self):
        for role, destination in (
            ({}, "visits"),
            ({"is_staff": True}, "dashboard:overview"),
            ({"is_staff": True, "is_superuser": True}, "dashboard:overview"),
        ):
            user = User.objects.create_user(f"user{len(role)}@example.test", **role)
            self.client.force_login(user)
            for route in ("sign_in", "sign_up", "recover"):
                response = self.client.get(reverse("accounts:" + route))
                self.assertRedirects(response, reverse(destination), fetch_redirect_response=False)
            self.assertContains(self.client.get("/"), reverse(destination))

    def test_booking_uses_shared_form(self):
        response = self.client.get(reverse("booking"))
        self.assertTemplateUsed(response, "accounts/form.html")
        self.assertContains(response, 'id="access"', count=1)
        self.assertContains(response, reverse("accounts:password_reset"))
        self.assertContains(response, "Le tue scelte sono state mantenute")

    def test_invalid_reset_link_returns_to_recovery(self):
        url = reverse("accounts:reset_confirm", args=["bad", "expired"])
        response = self.client.get(url)
        self.assertContains(response, "Link non valido o scaduto")
        self.assertContains(response, reverse("accounts:recover"))
        self.assertNotContains(response, 'name="new_password1"')
