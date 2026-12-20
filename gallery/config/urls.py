from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView
from django.views.i18n import set_language

urlpatterns = [
    path("", TemplateView.as_view(template_name="welcome.html"), name="home"),
    path("language/", set_language, name="set_language"),
    path("", include("accounts.urls")),
    path("api/", include("exhibitions.urls")),
    path("api/accounts/", include("bookings.urls")),
    path("admin/", admin.site.urls),
]
