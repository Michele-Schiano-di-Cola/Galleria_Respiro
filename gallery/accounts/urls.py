from django.contrib.auth import views
from django.urls import path, reverse_lazy

from . import api
from .views import access, management

app_name = "accounts"

urlpatterns = [
    path("dashboard/users/", management, name="management"),
    path("accounts/login/", access, {"mode": "login"}, name="sign_in"),
    path("accounts/register/", access, {"mode": "register"}, name="sign_up"),
    path("accounts/forgot-password/", access, {"mode": "reset"}, name="recover"),
    path("api/accounts/session/", api.SessionView.as_view(), name="session"),
    path("api/accounts/register/", api.RegistrationView.as_view(), name="register"),
    path("api/accounts/login/", api.LoginView.as_view(), name="login"),
    path("api/accounts/logout/", api.LogoutView.as_view(), name="logout"),
    path("api/accounts/profile/", api.ProfileView.as_view(), name="profile"),
    path("api/accounts/password/change/", api.PasswordChangeView.as_view(), name="password_change"),
    path("api/accounts/password/reset/", api.PasswordResetView.as_view(), name="password_reset"),
    path("api/accounts/delete/", api.DeleteAccountView.as_view(), name="delete"),
    path("api/accounts/staff/users/", api.StaffUsersView.as_view(), name="staff_users"),
    path("api/accounts/staff/users/<int:user_id>/", api.StaffUserView.as_view(), name="staff_user"),
    path(
        "accounts/reset/<uidb64>/<token>/",
        views.PasswordResetConfirmView.as_view(
            template_name="accounts/reset_confirm.html",
            success_url=reverse_lazy("accounts:reset_complete"),
        ),
        name="reset_confirm",
    ),
    path(
        "accounts/reset/complete/",
        views.PasswordResetCompleteView.as_view(template_name="accounts/reset_complete.html"),
        name="reset_complete",
    ),
]
