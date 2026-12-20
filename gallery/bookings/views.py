from uuid import UUID

from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie

from dashboard.permissions import staff_only
from dashboard.queries import titles
from exhibitions.models import TimeSlot
from exhibitions.views import programme

from . import queries, records
from .models import Booking
from .profile import profile_context


@staff_only
def management(request):
    slots = TimeSlot.objects.filter(exhibition__status__in=["published", "cancelled"])
    return render(request, "bookings/management.html", {
        "shows": titles(request.LANGUAGE_CODE).items(),
        "schedule": [{
            "id": slot.pk, "show": slot.exhibition_id,
            "date": timezone.localdate(slot.starts_at).isoformat(),
            "time": timezone.localtime(slot.starts_at).strftime("%H:%M") + " – " +
                    timezone.localtime(slot.ends_at).strftime("%H:%M"),
            "active": slot.active,
        } for slot in slots],
    })


@never_cache
@ensure_csrf_cookie
def visits(request):
    if not request.user.is_authenticated:
        return redirect("accounts:sign_in")
    if request.user.is_staff:
        return render(request, "bookings/visits.html")
    tab = request.GET.get("tab", "bookings")
    if tab not in ("bookings", "history", "notifications", "settings"):
        tab = "bookings"
    return render(request, "bookings/profile.html", profile_context(request.user, request.LANGUAGE_CODE, tab))


@never_cache
@ensure_csrf_cookie
def booking(request):
    user = request.user
    if user.is_authenticated and not user.can_book:
        return redirect("dashboard:overview")
    now = timezone.now()
    rows = queries.personal(user) if user.is_authenticated else None
    code = request.GET.get("edit") or request.GET.get("ticket")
    record = None
    if code:
        if rows is None:
            return redirect("visits")
        try:
            row = rows.get(booking_code=UUID(code))
        except (ValueError, Booking.DoesNotExist):
            raise Http404 from None
        record = records.details(row, request.LANGUAGE_CODE, now, False)
        if record["history"] or (request.GET.get("edit") and not record["can_edit"]):
            return redirect("visits")

    active = []
    if rows is not None:
        active = list(rows.filter(cancelled_at=None, slot__exit_by__gt=now).values_list(
            "slot__exhibition_id", flat=True,
        ))
    shows, _ = programme(request.LANGUAGE_CODE, now)
    return render(request, "bookings/booking.html", {
        "shows": shows,
        "booking_data": {
            "visitor": user.get_full_name() or user.email if user.is_authenticated else "",
            "active": active,
            "original": record if request.GET.get("edit") else None,
            "ticket": record if not request.GET.get("edit") else None,
        },
    })
