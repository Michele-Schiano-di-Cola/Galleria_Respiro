import re
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch
from urllib.parse import urlsplit

from django.contrib.auth import SESSION_KEY
from django.core import mail
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from accounts.models import Role, User


class AccountTests(TestCase):
    password = "Local-Visitor-8412"
    new_password = "Changed-Password-9536"

    @classmethod
    def setUpTestData(cls):
        cls.visitor = User.objects.create_user("test@example.org", cls.password, first_name="Ada", last_name="Rossi")
        cls.admin = User.objects.create_user("staff@example.org", cls.password, is_staff=True)
        cls.head = User.objects.create_superuser("head@example.org", cls.password)

    def post(self, name, data=None):
        return self.client.post(reverse("accounts:" + name), data or {}, content_type="application/json")

    def registration(self, **fields):
        return {
            "first_name": "Luca",
            "last_name": "Verdi",
            "email": "Luca@example.org",
            "password1": self.password,
            "password2": self.password,
        } | fields

    def test_management_access_and_permissions(self):
        page = reverse("accounts:management")
        for actor in (None, self.visitor, self.admin, self.head):
            if actor:
                self.client.force_login(actor)
            allowed = actor in (self.admin, self.head)
            self.assertEqual(self.client.get(page).status_code, 200 if allowed else 403)
            for target in (self.visitor, self.admin, self.head):
                url = reverse("accounts:staff_user", args=[target.pk])
                permitted = allowed and (target == self.visitor or actor == self.head and target == self.admin)
                response = self.client.patch(url, {"first_name": "Anna", "last_name": "Costa"},
                                             content_type="application/json")
                self.assertEqual(response.status_code, 200 if permitted else 403 if actor else 401)

    def test_managed_password_and_immutable_fields(self):
        url = reverse("accounts:staff_user", args=[self.admin.pk])
        password = "NewSecureTest-2385"
        payload = {"new_password1": password, "new_password2": password}

        def change(data):
            return self.client.patch(url, data, content_type="application/json").status_code

        self.client.force_login(self.admin)
        self.assertEqual(change(payload), 403)
        self.client.force_login(self.head)
        for extra in ({"email": "new@example.org"}, {"role": "head_admin"}, {"new_password2": "different"}):
            self.assertEqual(change(payload | extra), 400)
        self.assertEqual(change(payload), 200)
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.check_password(password))
        self.assertFalse(self.admin.is_superuser)

    def delete_managed(self, user):
        return self.client.delete(reverse("accounts:staff_user", args=[user.pk]))

    def test_registration_login_and_logout(self):
        response = self.post("register", self.registration())
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email="luca@example.org")
        self.assertEqual(user.role, Role.VISITOR)
        self.assertTrue(user.check_password(self.password))
        self.assertNotIn("password", response.json()["user"])
        self.assertNotIn("username", response.json()["user"])
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(self.post("login", {"email": "LUCA@example.org", "password": self.password}).status_code, 200)
        self.assertEqual(self.client.session[SESSION_KEY], str(user.pk))
        self.assertEqual(self.post("logout").status_code, 200)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_duplicate_email_is_case_insensitive(self):
        response = self.post("register", self.registration(email=" TEST@example.org "))
        self.assertEqual(response.status_code, 400)
        self.assertIn("email", response.json()["errors"])
        self.assertEqual(User.objects.count(), 3)

    def test_registration_rejects_bad_fields_and_privilege_flags(self):
        for fields in [
            {"first_name": " "}, {"email": "invalid"}, {"last_name": ""},
            {"password1": "123", "password2": "123"}, {"password2": "wrong"},
            {"is_superuser": "true"}, {"role": "admin"}, {"is_staff": True},
        ]:
            with self.subTest(fields=fields):
                self.assertEqual(self.post("register", self.registration(**fields)).status_code, 400)
        self.assertEqual(User.objects.count(), 3)

    def test_unauthenticated_access_and_invalid_json(self):
        for name in ("staff_users", "profile"):
            self.assertEqual(self.client.get(reverse("accounts:" + name)).status_code, 401)
        self.assertEqual(self.post("delete").status_code, 401)
        url = reverse("accounts:login")
        self.assertEqual(self.client.post(url, {}).status_code, 415)
        for data in ("{", "[]", "null", '{"email":42}'):
            self.assertEqual(self.client.post(url, data, content_type="application/json").status_code, 400)

    def test_login_requires_csrf_and_rotates_cookie(self):
        client = Client(enforce_csrf_checks=True)
        url = reverse("accounts:login")
        data = {"email": self.visitor.email, "password": self.password}
        self.assertIsNone(client.get(reverse("accounts:session")).json()["user"])
        token = client.cookies["csrftoken"].value
        self.assertEqual(client.post(url, data, content_type="application/json").status_code, 403)
        response = client.post(url, data, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(token, client.cookies["csrftoken"].value)
        self.assertEqual(client.get(reverse("accounts:session")).json()["user"]["id"], self.visitor.id)
        self.assertEqual(client.post(reverse("accounts:delete"), {"password": self.password}, content_type="application/json").status_code, 403)

    def test_login_does_not_disclose_unknown_or_disabled_account(self):
        bad = self.post("login", {"email": self.visitor.email, "password": "wrong"})
        missing = self.post("login", {"email": "absent@example.org", "password": self.password})
        self.visitor.is_active = False
        self.visitor.save()
        disabled = self.post("login", {"email": self.visitor.email, "password": self.password})
        self.assertEqual(bad.status_code, 401)
        self.assertEqual(bad.json(), missing.json())
        self.assertEqual(bad.json(), disabled.json())
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_profile_only_allows_name_changes(self):
        self.client.force_login(self.visitor)
        url = reverse("accounts:profile")
        for field in ("email", "id", "role", "is_staff", "password"):
            self.assertEqual(self.client.patch(url, {field: "change"}, content_type="application/json").status_code, 400)
        result = self.client.patch(url, {"last_name": "Bianchi"}, content_type="application/json")
        self.assertEqual(result.status_code, 200)
        self.visitor.refresh_from_db()
        self.assertEqual(self.visitor.last_name, "Bianchi")
        self.assertEqual(self.visitor.first_name, "Ada")
        self.assertEqual(self.visitor.email, "test@example.org")

    def test_password_change_keeps_current_session_only(self):
        other = Client()
        for client in (self.client, other):
            client.force_login(self.visitor)
        fields = {"new_password1": self.new_password, "new_password2": self.new_password}
        self.assertEqual(self.post("password_change", fields | {"old_password": "wrong"}).status_code, 400)
        self.assertEqual(self.post("password_change", fields | {"old_password": self.password}).status_code, 200)
        self.visitor.refresh_from_db()
        self.assertTrue(self.visitor.check_password(self.new_password))
        url = reverse("accounts:profile")
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(other.get(url).status_code, 401)

    def test_reset_response_is_generic_and_link_works_only_once(self):
        missing = self.post("password_reset", {"email": "absent@example.org"})
        self.assertEqual(len(mail.outbox), 0)
        response = self.post("password_reset", {"email": "TEST@example.org"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(missing.json(), response.json())
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.visitor.email])
        self.assertIn("Reimposta", message.subject)
        link = urlsplit(re.search(r"https?://\S+", message.body).group()).path
        form = self.client.get(link, follow=True)
        self.assertTrue(form.context["validlink"])
        response = self.client.post(form.redirect_chain[-1][0], {
            "new_password1": self.new_password, "new_password2": self.new_password,
        }, follow=True)
        self.assertContains(response, "Password aggiornata")
        self.assertFalse(self.client.get(link, follow=True).context["validlink"])
        self.visitor.refresh_from_db()
        self.assertTrue(self.visitor.check_password(self.new_password))

    @override_settings(PASSWORD_RESET_TIMEOUT=-1)
    def test_expired_link_and_english_translation(self):
        self.client.cookies["django_language"] = "en"
        self.post("password_reset", {"email": self.visitor.email})
        self.assertIn("Reset your password", mail.outbox[0].subject)
        link = urlsplit(re.search(r"https?://\S+", mail.outbox[0].body).group()).path
        self.assertContains(self.client.get(link, follow=True), "Invalid or expired link")

    def test_only_active_visitors_can_book(self):
        for user in (self.visitor, self.admin, self.head):
            self.client.force_login(user)
            profile = self.client.get(reverse("accounts:profile")).json()["user"]
            self.assertEqual(profile["can_book"], user == self.visitor)
        self.visitor.is_active = False
        self.assertFalse(self.visitor.can_book)

    def test_visitor_cannot_manage_users(self):
        self.client.force_login(self.visitor)
        self.assertEqual(self.client.get(reverse("accounts:staff_users")).status_code, 403)
        self.assertEqual(self.post("staff_users", self.registration(role="admin")).status_code, 403)
        self.assertEqual(self.delete_managed(self.head).status_code, 403)
        self.assertEqual(self.delete_managed(self.visitor).status_code, 403)

    def test_admin_can_create_only_admin_and_delete_only_visitor(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.post("staff_users", self.registration(role="head_admin")).status_code, 403)
        self.assertEqual(self.post("staff_users", self.registration(role="admin", is_superuser="1")).status_code, 400)
        self.assertEqual(self.post("staff_users", self.registration(role="visitor")).status_code, 400)
        result = self.post("staff_users", self.registration(role="admin"))
        self.assertEqual(result.status_code, 201)
        other = User.objects.get(pk=result.json()["user"]["id"])
        self.assertEqual(other.role, Role.ADMIN)
        for target in (self.admin, other, self.head):
            self.assertEqual(self.delete_managed(target).status_code, 403)
        self.assertEqual(self.delete_managed(self.visitor).status_code, 200)
        self.assertEqual(self.delete_managed(self.visitor).status_code, 404)

    def test_head_creates_both_staff_roles_but_never_removes_another_head(self):
        self.client.force_login(self.head)
        for role in ("head_admin", "admin"):
            result = self.post("staff_users", self.registration(role=role, email=f"{role}@example.org"))
            self.assertEqual(result.status_code, 201)
            self.assertEqual(result.json()["user"]["role"], role)
        other = User.objects.get(email="head_admin@example.org")
        self.assertEqual(self.delete_managed(other).status_code, 403)
        self.assertEqual(self.delete_managed(self.head).status_code, 403)
        self.assertEqual(self.delete_managed(self.admin).status_code, 200)
        self.assertEqual(self.delete_managed(self.visitor).status_code, 200)
        users = self.client.get(reverse("accounts:staff_users")).json()["users"]
        self.assertEqual(len(users), 3)
        self.assertIn(other.id, [user["id"] for user in users])

    def test_self_deletion_requires_password_and_ends_session(self):
        for user in (self.visitor, self.admin, self.head):
            self.client.force_login(user)
            self.assertEqual(self.post("delete", {"password": "wrong"}).status_code, 403)
            self.assertTrue(User.objects.filter(pk=user.pk).exists())
            self.assertEqual(self.post("delete", {"password": self.password}).status_code, 200)
            self.assertFalse(User.objects.filter(pk=user.pk).exists())
            self.assertNotIn(SESSION_KEY, self.client.session)

    @patch.dict("os.environ", {"DJANGO_SUPERUSER_PASSWORD": "Local-Staff-7193"})
    def test_bootstrap_command_only_when_no_head_exists(self):
        def bootstrap():
            call_command(
                "createsuperuser", email="new@example.org", first_name="Elena",
                last_name="Rossi", interactive=False, stdout=StringIO(),
            )

        with self.assertRaises(CommandError):
            bootstrap()
        self.client.force_login(self.head)
        self.assertEqual(self.post("delete", {"password": self.password}).status_code, 200)
        bootstrap()
        self.assertEqual(User.objects.get(email="new@example.org").role, Role.HEAD_ADMIN)

    def test_django_admin_is_read_only_even_for_head(self):
        for actor in (self.admin, self.head):
            self.client.force_login(actor)
            self.assertEqual(self.client.get(reverse("admin:accounts_user_changelist")).status_code, 200)
            self.assertEqual(self.client.get(reverse("admin:accounts_user_add")).status_code, 403)
            for action in ("change", "delete"):
                url = reverse("admin:accounts_user_" + action, args=[self.head.pk])
                self.assertEqual(self.client.post(url, {"is_staff": "0"}).status_code, 403)
            self.assertTrue(User.objects.filter(pk=self.head.pk, is_superuser=True).exists())


class LocalRecoveryTests(TestCase):
    @override_settings(EMAIL_BACKEND="django.core.mail.backends.console.EmailBackend")
    def test_console_delivery_and_admin_login_by_email(self):
        password = "Local-Staff-7193"
        head = User.objects.create_superuser("head@example.org", password)
        output = StringIO()
        with redirect_stdout(output):
            response = self.client.post(
                reverse("accounts:password_reset"),
                {"email": head.email},
                content_type="application/json",
                HTTP_HOST="127.0.0.1:8000",
            )
        self.assertIn("http://127.0.0.1:8000/accounts/reset/", output.getvalue())
        self.assertNotIn("reset/", response.content.decode())
        login = self.client.post(
            reverse("admin:login"), {"username": head.email, "password": password}
        )
        self.assertRedirects(login, reverse("admin:index"))
