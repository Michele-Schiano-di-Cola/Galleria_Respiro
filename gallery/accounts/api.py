import json

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.forms import PasswordChangeForm, PasswordResetForm, SetPasswordForm
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie

from bookings.models import Notification

from . import queries, services
from .forms import DeletionForm, LoginForm, ProfileForm, RegistrationForm, StaffCreationForm
from .models import User


def user_data(user):
    return {
        "id": user.pk,
        "email": user.email,
        "first_name": user.first_name,
        "last_name": user.last_name,
        "role": user.role,
        "can_book": user.can_book,
    }


def error(code, status):
    return JsonResponse({"error": code}, status=status)


def form_errors(form):
    return JsonResponse({"errors": form.errors.get_json_data()}, status=400)


@method_decorator(never_cache, name="dispatch")
class AccountView(View):
    public = False
    staff_only = False

    def dispatch(self, request, *args, **kwargs):
        if not self.public and not request.user.is_authenticated:
            return error("authentication_required", 401)
        if self.staff_only and not request.user.is_staff:
            return error("permission_denied", 403)
        if request.method in ("POST", "PATCH"):
            if request.content_type != "application/json":
                return error("json_required", 415)
            try:
                self.data = json.loads(request.body)
            except (ValueError, RecursionError):
                return error("invalid_json", 400)
            if not isinstance(self.data, dict) or not all(
                isinstance(value, str) for value in self.data.values()
            ):
                return error("invalid_payload", 400)
        try:
            return super().dispatch(request, *args, **kwargs)
        except PermissionDenied:
            return error("permission_denied", 403)
        except User.DoesNotExist:
            return error("user_not_found", 404)

    def validate(self, form):
        if self.data.keys() - form.fields.keys():
            return error("unexpected_fields", 400)
        if not form.is_valid():
            return form_errors(form)


class SessionView(AccountView):
    public = True

    @method_decorator(ensure_csrf_cookie)
    def get(self, request):
        user = user_data(request.user) if request.user.is_authenticated else None
        return JsonResponse({"user": user})


class RegistrationView(AccountView):
    public = True

    def post(self, request):
        if request.user.is_authenticated:
            return error("already_authenticated", 409)
        form = RegistrationForm(self.data)
        if failure := self.validate(form):
            return failure
        try:
            user = services.create_visitor(form)
        except IntegrityError:
            return error("email_unavailable", 409)
        return JsonResponse({"user": user_data(user)}, status=201)


class LoginView(AccountView):
    public = True

    def post(self, request):
        form = LoginForm(self.data)
        if failure := self.validate(form):
            return failure
        user = authenticate(request, **form.cleaned_data)
        if user is None:
            return error("invalid_credentials", 401)
        login(request, user)
        return JsonResponse({"user": user_data(user)})


class LogoutView(AccountView):
    def post(self, request):
        logout(request)
        return JsonResponse({"user": None})


class ProfileView(AccountView):
    def get(self, request):
        unread = Notification.objects.filter(booking__user=request.user, read_at=None).count()
        return JsonResponse({"user": user_data(request.user), "unread_notifications": unread})

    def patch(self, request):
        data = {"first_name": request.user.first_name, "last_name": request.user.last_name}
        form = ProfileForm(data | self.data, instance=request.user)
        if failure := self.validate(form):
            return failure
        return JsonResponse({"user": user_data(services.update_profile(form))})


class PasswordChangeView(AccountView):
    def post(self, request):
        form = PasswordChangeForm(request.user, self.data)
        if failure := self.validate(form):
            return failure
        user = form.save()
        update_session_auth_hash(request, user)
        return JsonResponse({"status": "password_changed"})


class PasswordResetView(AccountView):
    public = True

    def post(self, request):
        form = PasswordResetForm(self.data)
        if failure := self.validate(form):
            return failure
        form.save(
            request=request,
            use_https=request.is_secure(),
            email_template_name="accounts/reset_email.txt",
            subject_template_name="accounts/reset_subject.txt",
            extra_email_context={"language": request.LANGUAGE_CODE},
        )
        return JsonResponse({"status": "request_received"})


class DeleteAccountView(AccountView):
    def post(self, request):
        form = DeletionForm(self.data)
        if failure := self.validate(form):
            return failure
        services.delete_own_account(request.user, form.cleaned_data["password"])
        logout(request)
        return JsonResponse({"status": "account_deleted"})


class StaffUsersView(AccountView):
    staff_only = True

    def get(self, request):
        return JsonResponse({"users": [user_data(user) for user in queries.list_users()]})

    def post(self, request):
        form = StaffCreationForm(self.data)
        if failure := self.validate(form):
            return failure
        try:
            user = services.create_staff(request.user, form)
        except IntegrityError:
            return error("email_unavailable", 409)
        return JsonResponse({"user": user_data(user)}, status=201)


class StaffUserView(AccountView):
    staff_only = True

    def patch(self, request, user_id):
        target = services.managed_account(request.user, user_id)
        if "new_password1" in self.data or "new_password2" in self.data:
            form = SetPasswordForm(target, self.data)
            if failure := self.validate(form):
                return failure
            form.save()
            return JsonResponse({"status": "password_changed"})
        form = ProfileForm(self.data, instance=target)
        if failure := self.validate(form):
            return failure
        return JsonResponse({"user": user_data(services.update_profile(form))})

    def delete(self, request, user_id):
        services.delete_managed_account(request.user, user_id)
        return JsonResponse({"status": "account_deleted"})
