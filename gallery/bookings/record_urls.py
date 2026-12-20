from django.urls import path

from . import records

app_name = "records"

urlpatterns = [
    path("bookings/", records.Collection.as_view(), name="list"),
    path("bookings/<uuid:code>/", records.Detail.as_view(), name="detail"),
    path("bookings/<uuid:code>/qr/", records.Document.as_view(format="qr"), name="qr"),
    path("bookings/<uuid:code>/pdf/", records.Document.as_view(), name="pdf"),
    path("staff/bookings/", records.Collection.as_view(staff=True), name="staff_list"),
    path("staff/bookings/<uuid:code>/", records.Detail.as_view(staff=True), name="staff_detail"),
    path("staff/bookings/<uuid:code>/movements/", records.Movements.as_view(), name="movements"),
    path("staff/reception/", records.Reception.as_view(), name="reception"),
    path("staff/attendance/", records.Attendance.as_view(), name="attendance"),
]
