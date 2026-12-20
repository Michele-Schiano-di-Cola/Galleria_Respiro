from django.urls import path

from . import api

app_name = "bookings"

urlpatterns = [
    path("notifications/", api.notifications, name="notifications"),
    path("notifications/<int:pk>/read/", api.mark_read, name="mark_read"),
]
