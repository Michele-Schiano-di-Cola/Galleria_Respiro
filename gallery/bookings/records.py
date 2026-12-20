import json
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.http import HttpResponse, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache

from dashboard.queries import live
from exhibitions.models import TimeSlot
from exhibitions.queries import active_slots

from . import queries, services, tickets
from .models import Booking


def details(row, language, now, staff):
    slot = row.slot
    valid = not row.cancelled_at and not row.entered
    state = queries.state(row, now)
    data = {
        "booking_code": row.booking_code, "state": state,
        "exhibition_id": slot.exhibition_id, "title": tickets.title_for(row, language),
        "slot_id": row.slot_id, "starts_at": timezone.localtime(slot.starts_at),
        "ends_at": timezone.localtime(slot.ends_at), "exit_by": timezone.localtime(slot.exit_by),
        "wristband": tickets.wristband(slot, language),
        "party_size": row.party_size, "full_count": row.full_count,
        "reduced_count": row.reduced_count, "free_count": row.free_count,
        "price_cents": row.unit_price_cents, "reduced_price_cents": row.reduced_price_cents,
        "total_cents": row.total_cents, "price_notice": tickets.price_notice(row, language),
        "entered": row.entered, "exited": row.exited, "present": row.entered - row.exited,
        "missing": row.party_size - row.entered if now >= slot.ends_at and not row.cancelled_at else 0,
        "can_edit": valid and slot.starts_at >= now + queries.ONLINE_NOTICE,
        "can_cancel": valid and slot.starts_at >= now + queries.ONLINE_NOTICE,
        "cancellation_reason": row.cancellation_reason,
        "history": state in ("cancelled_by_visitor", "cancelled_by_gallery", "completed", "no_show"),
    }
    if staff:
        data.update(
            color=tickets.COLORS[slot.wristband_color][1],
            overdue_minutes=max(0, int((now - slot.exit_by).total_seconds() // 60)) if state == "overdue" else 0,
            name=row.user.get_full_name() if row.user_id else row.guest_name,
            payment_method=row.payment_method, walk_in=bool(row.guest_name), payment_verified=bool(row.payment_verified_at),
            can_enter=not row.cancelled_at and slot.active and slot.exhibition.status == "published" and slot.starts_at <= now < slot.ends_at and row.entered < row.party_size,
        )
    if not data["history"]:
        data["qr"] = reverse("records:qr", args=[row.booking_code])
        data["pdf"] = reverse("records:pdf", args=[row.booking_code])
    return data


def body(request, fields):
    if request.content_type != "application/json":
        raise ValidationError("json_required")
    try:
        data = json.loads(request.body)
    except (ValueError, RecursionError):
        raise ValidationError("invalid_json") from None
    if not isinstance(data, dict) or data.keys() - set(fields):
        raise ValidationError("invalid_payload")
    return data


@method_decorator(never_cache, name="dispatch")
class BookingView(View):
    staff = False

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "authentication_required"}, status=401)
        try:
            if self.staff:
                services.require_staff(request.user)
            elif not request.user.can_book:
                raise PermissionDenied
            return super().dispatch(request, *args, **kwargs)
        except PermissionDenied:
            return JsonResponse({"error": "permission_denied"}, status=403)
        except (Booking.DoesNotExist, TimeSlot.DoesNotExist):
            return JsonResponse({"error": "not_found"}, status=404)
        except ValidationError as error:
            code = error.messages[0]
            status = 409 if code in ("already_booked", "insufficient_capacity", "gallery_full", "price_changed", "booking_changed") else 400
            return JsonResponse({"error": code}, status=status)

    def rows(self, request):
        return queries.bookings() if self.staff else queries.personal(request.user)

    def result(self, request, code, status=200):
        row = self.rows(request).get(booking_code=code)
        return JsonResponse(details(row, request.LANGUAGE_CODE, timezone.now(), self.staff), status=status)


class Collection(BookingView):
    def get(self, request):
        if self.staff:
            try:
                if request.GET.get("date"):
                    date.fromisoformat(request.GET["date"])
                for key in ("exhibition", "slot"):
                    if request.GET.get(key) and not 0 < int(request.GET[key]) < 2**63:
                        raise ValueError
            except ValueError:
                raise ValidationError("invalid_filter") from None
            rows = queries.search(request.GET)
        else:
            rows = self.rows(request).order_by("-slot__starts_at")
        now = timezone.now()
        if self.staff and "page" in request.GET:
            rows = queries.filter_state(rows, request.GET.get("state"), now)
            page = Paginator(rows.order_by("slot__starts_at", "pk"), 8).get_page(request.GET["page"])
            items = []
            for row in page:
                data = details(row, request.LANGUAGE_CODE, now, True)
                items.append({key: data[key] for key in (
                    "booking_code", "title", "name", "state", "starts_at", "ends_at", "party_size", "walk_in",
                )})
            return JsonResponse({"bookings": items, "page": page.number, "pages": page.paginator.num_pages,
                                 "count": page.paginator.count})
        items = [details(row, request.LANGUAGE_CODE, now, self.staff) for row in rows]
        return JsonResponse({"bookings": items})

    def post(self, request):
        fields = ["slot_id", *services.COUNT_FIELDS, "terms_accepted", "expected_total"]
        if self.staff:
            fields.append("guest_name")
        data = body(request, fields)
        if data.get("terms_accepted") is not True:
            raise ValidationError("terms_required")
        booking = services.reserve(
            request.user, data.get("slot_id"), *(data.get(key, 0) for key in services.COUNT_FIELDS),
            expected_total=data.get("expected_total"),
            guest_name=data.get("guest_name", "") if self.staff else None,
        )
        return self.result(request, booking.booking_code, 201)


class Detail(BookingView):
    def get(self, request, code):
        return self.result(request, code)

    def patch(self, request, code):
        fields = ["slot_id", *services.COUNT_FIELDS]
        data = body(request, fields + (["reason"] if self.staff else []))
        if not data.keys() & set(fields):
            raise ValidationError("empty_update")
        services.change(request.user, code, data)
        return self.result(request, code)

    def delete(self, request, code):
        reason = body(request, ["reason"]).get("reason") if self.staff else ""
        services.cancel(request.user, code, reason)
        return self.result(request, code)


@method_decorator(never_cache, name="dispatch")
class Document(View):
    format = "pdf"

    def get(self, request, code):
        if not request.user.is_authenticated:
            return JsonResponse({"error": "authentication_required"}, status=401)
        rows = queries.bookings() if request.user.is_staff else queries.personal(request.user)
        row = rows.filter(booking_code=code).first()
        if not row:
            return JsonResponse({"error": "not_found"}, status=404)
        if row.cancelled_at or queries.state(row, timezone.now()) in ("completed", "no_show"):
            return JsonResponse({"error": "inactive_booking"}, status=410)
        if self.format == "qr":
            return HttpResponse(tickets.qr_png(row), content_type="image/png")
        response = HttpResponse(tickets.ticket_pdf(row, request.LANGUAGE_CODE), content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="booking-{code}.pdf"'
        return response


class Reception(BookingView):
    staff = True

    def get(self, request):
        language = request.LANGUAGE_CODE
        summary = live(language)
        now = summary["timestamp"]
        slots = Q(starts_at__date=now.date())
        scope = Q(slot__starts_at__date=now.date()) | Q(entered__gt=F("exited"))
        if request.GET.get("slot"):
            try:
                selected = int(request.GET["slot"])
                if not 0 < selected < 2**63:
                    raise ValueError
            except ValueError:
                raise ValidationError("invalid_filter") from None
            slots |= Q(pk=selected)
            scope |= Q(slot_id=selected)
        rows = self.rows(request).filter(scope).order_by("slot__starts_at", "pk")
        bookings = [details(row, language, now, True) for row in rows]
        turns = {row["slot_id"]: {key: row[key] for key in ("starts_at", "ends_at", "wristband")}
                 for row in bookings}
        current = None
        for slot in active_slots().filter(slots, exhibition__status="published").select_related("exhibition"):
            turns[slot.pk] = {
                "starts_at": timezone.localtime(slot.starts_at), "ends_at": timezone.localtime(slot.ends_at),
                "wristband": tickets.wristband(slot, language),
            }
            if slot.starts_at <= now < slot.ends_at:
                current = {
                    "slot_id": slot.pk, "available": slot.capacity - slot.occupied,
                    "price_cents": slot.exhibition.price_cents,
                    "reduced_price_cents": slot.exhibition.reduced_price_cents,
                    **turns[slot.pk],
                }
        return JsonResponse({
            "summary": summary, "current": current, "bookings": bookings,
            "slots": [{"id": key, **value} for key, value in turns.items()],
        })


class Movements(BookingView):
    staff = True

    def post(self, request, code):
        data = body(request, ("direction", "people", "payment_verified", "payment_method", "expected"))
        services.record_movement(
            request.user, code, data.get("direction"), data.get("people"), data.get("payment_verified"),
            data.get("payment_method"), expected=data.get("expected"),
        )
        return self.result(request, code)


class Attendance(BookingView):
    staff = True

    def get(self, request):
        return JsonResponse(queries.attendance())
