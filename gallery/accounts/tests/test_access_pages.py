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

    def test_public_header_separates_staff_account_from_dashboard(self):
        for head, role in ((False, "Admin"), (True, "Head Admin")):
            user = User.objects.create_user(f"staff{int(head)}@example.test", is_staff=True, is_superuser=head,
                                            first_name="Ada", last_name="Rossi")
            self.client.force_login(user)
            for language, logout in (("it", "Esci"), ("en", "Sign out")):
                with self.subTest(role=role, language=language):
                    self.client.cookies["django_language"] = language
                    page = self.client.get("/")
                    self.assertContains(page, 'id="staff-account"', count=1)
                    self.assertContains(page, 'data-dialog="staff-account"', count=2)
                    self.assertContains(page, 'class="book dashboard-link" href="/dashboard/"')
                    self.assertContains(page, "Ada Rossi")
                    self.assertContains(page, f"<strong>{role}</strong>")
                    self.assertContains(page, f">{logout}</button>")
                    self.assertNotContains(page, 'class="book" href="/book/"')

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
