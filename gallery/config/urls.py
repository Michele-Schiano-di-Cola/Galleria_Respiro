from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView
from django.views.i18n import set_language

from bookings.views import booking, management, visits
from exhibitions import views as exhibitions

from . import public

admin.site.index_template = "bookings/admin_index.html"

urlpatterns = [
    path("", include("dashboard.urls")),
    path("dashboard/bookings/", management, name="manage_bookings"),
    path("book/", booking, name="booking"),
    path("visits/", visits, name="visits"),
    path("api/", include("bookings.record_urls")),
    path("", public.home, name="home"),
    path("dashboard/exhibitions/", exhibitions.management, name="manage_exhibitions"),
    path("exhibitions/", exhibitions.catalogue, name="catalogue"),
    path("exhibitions/<int:pk>/", exhibitions.detail, name="exhibition_detail"),
    path("gallery/", TemplateView.as_view(template_name="gallery.html"), name="gallery"),
    path("plan-your-visit/", public.plan_visit, name="plan_visit"),
    path("language/", set_language, name="set_language"),
    path("", include("accounts.urls")),
    path("api/", include("exhibitions.urls")),
    path("api/accounts/", include("bookings.urls")),
    path("admin/", admin.site.urls),
]

if settings.DEBUG:
    from .preview import components

    urlpatterns.append(path("components/", components, name="components"))
