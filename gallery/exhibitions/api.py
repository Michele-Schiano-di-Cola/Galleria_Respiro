import json
from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q, Sum
from django.http import FileResponse, JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache

from bookings.models import Booking
from bookings.queries import ONLINE_NOTICE
from bookings.tickets import COLORS

from . import editor, images, queries, services
from .forms import EDITABLE, TEXT_FIELDS, TIME_FIELDS
from .models import Exhibition, ExhibitionImage, TimeSlot


def local_time(instant):
    return timezone.localtime(instant).isoformat(timespec="minutes")


def slot_data(slot, now, published):
    return {
        "id": slot.pk,
        "starts_at": local_time(slot.starts_at),
        "ends_at": local_time(slot.ends_at),
        "exit_by": local_time(slot.exit_by),
        "letter": slot.letter,
        "wristband_color": slot.wristband_color,
        "capacity": slot.capacity,
        "available": slot.capacity - slot.occupied if published and slot.ends_at > now else 0,
        "online_open": published and slot.starts_at >= now + ONLINE_NOTICE,
    }


def exhibition_data(show, language, staff=False, detail=False, group_size=1, day=None):
    now = timezone.now()
    texts = {
        row.language: {name: getattr(row, name) for name in TEXT_FIELDS}
        for row in show.translations.all()
    }
    photos = []
    for image in show.images.all():
        if not detail and image.position:
            continue
        url = reverse("exhibitions:image", args=[show.pk, image.position])
        photo = {"position": image.position, "url": url, "alt": getattr(image, "alt_" + language)}
        photo.update(focus_x=image.focus_x, focus_y=image.focus_y)
        if staff:
            photo.update(alt_it=image.alt_it, alt_en=image.alt_en)
        photos.append(photo)
    data = {
        "id": show.pk, "state": queries.state(show, now), "images": photos,
        "artists": show.artists, "categories": show.categories, "artwork_count": show.artwork_count,
        "start_date": show.start_date, "end_date": show.end_date,
        "price_cents": show.price_cents, "reduced_price_cents": show.reduced_price_cents,
        "free_price_cents": 0, "slot_minutes": show.slot_minutes,
        "slot_capacity": show.slot_capacity, "allow_extension": show.allow_extension,
    }
    if staff:
        data.update(translations=texts, revision=show.revision, cancellation_reason=show.cancellation_reason)
        for field in EDITABLE:
            value = getattr(show, field)
            if field in TIME_FIELDS and value:
                value = value.strftime("%H:%M")
            data[field] = value
    else:
        data.update(texts[language])
    if detail:
        published = show.status == Exhibition.Status.PUBLISHED
        slots = list(queries.slots_for(show)) if published or staff else []
        if day:
            slots = [slot for slot in slots if timezone.localdate(slot.starts_at) == day]
        estimates, suggested = queries.attendance(slots, now, group_size)
        data["slots"] = [
            slot_data(slot, now, published) | {
                "potential_visitors": estimates[slot.pk],
                "suggested": published and slot.pk in suggested,
            }
            for slot in slots
        ]
        if staff:
            for row, slot in zip(data["slots"], slots):
                row.update(reserved=slot.occupied, started=slot.starts_at <= now, ended=slot.ends_at <= now,
                           color=COLORS[slot.wristband_color][1])
        data["ticket_types"] = [
            {"type": "full", "min_age": 26, "price_cents": show.price_cents},
            {"type": "reduced", "min_age": 18, "max_age": 25, "price_cents": show.reduced_price_cents},
            {"type": "free", "price_cents": 0, "eligible": ["under_18", "disability", "one_companion"]},
        ]
    return data


def payload(request):
    if request.content_type != "application/json":
        raise ValidationError("json_required")
    try:
        data = json.loads(request.body)
    except (ValueError, RecursionError):
        raise ValidationError("invalid_json") from None
    if not isinstance(data, dict):
        raise ValidationError("invalid_payload")
    return data


@method_decorator(never_cache, name="dispatch")
class ExhibitionView(View):
    staff = False

    def dispatch(self, request, *args, **kwargs):
        try:
            if self.staff:
                if not request.user.is_authenticated:
                    return JsonResponse({"error": "authentication_required"}, status=401)
                services.require_staff(request.user)
            return super().dispatch(request, *args, **kwargs)
        except PermissionDenied:
            return JsonResponse({"error": "permission_denied"}, status=403)
        except (Exhibition.DoesNotExist, ExhibitionImage.DoesNotExist, FileNotFoundError):
            return JsonResponse({"error": "not_found"}, status=404)
        except ValidationError as error:
            details = error.message_dict if hasattr(error, "error_dict") else error.messages
            return JsonResponse({"errors": details}, status=400)


class Catalogue(ExhibitionView):
    def get(self, request, pk=None):
        shows = queries.exhibitions(self.staff)
        if pk is not None:
            size = request.GET.get("group_size", "1")
            if size not in ("1", "2", "3", "4", "5"):
                raise ValidationError("invalid_party_size")
            try:
                day = date.fromisoformat(request.GET["date"]) if "date" in request.GET else None
            except ValueError:
                raise ValidationError("invalid_date") from None
            data = exhibition_data(shows.get(pk=pk), request.LANGUAGE_CODE, self.staff, True, int(size), day)
            return JsonResponse(data)
        if not self.staff:
            now = timezone.now()
            if request.GET.get("archive") == "1":
                shows = shows.filter(status=Exhibition.Status.PUBLISHED, last_slot__lte=now).order_by("-last_slot")
            else:
                shows = shows.filter(
                    Q(status=Exhibition.Status.CANCELLED) | Q(last_slot__gt=now),
                    end_date__gte=timezone.localdate(),
                )
        rows = [exhibition_data(show, request.LANGUAGE_CODE, self.staff) for show in shows]
        if self.staff:
            capacities = dict(TimeSlot.objects.filter(active=True).values("exhibition_id").annotate(
                total=Sum("capacity")
            ).values_list("exhibition_id", "total"))
            booked = dict(Booking.objects.filter(slot__active=True, cancelled_at=None).values(
                "slot__exhibition_id"
            ).annotate(total=Sum("party_size")).values_list("slot__exhibition_id", "total"))
            for row in rows:
                row.update(capacity=capacities.get(row["id"], 0), reserved=booked.get(row["id"], 0))
        return JsonResponse({"exhibitions": rows})


class Management(Catalogue):
    staff = True

    def post(self, request, pk=None):
        data = payload(request)
        if pk is None:
            show = services.create_draft(request.user, data)
            return JsonResponse({"id": show.pk, "revision": show.revision}, status=201)
        if data.keys() - {"action", "changes", "reason", "confirmation", "preview"}:
            raise ValidationError("unexpected_fields")
        preview = data.get("preview", False)
        if type(preview) is not bool:
            raise ValidationError("invalid_preview")
        show, impact = services.change_exhibition(
            request.user, pk, data.get("action", "edit"), data.get("changes", {}),
            data.get("reason", ""), data.get("confirmation"), preview,
        )
        if preview or show is None:
            return JsonResponse({"impact": impact}, status=200 if preview else 409)
        return JsonResponse({"id": show.pk, "revision": show.revision, "impact": impact})

    def delete(self, request, pk=None):
        if not pk:
            raise ValidationError("missing_id")
        revision = payload(request).get("revision") if request.body else None
        services.delete_draft(request.user, pk, revision)
        return JsonResponse({"status": "deleted"})


class CalendarPreview(ExhibitionView):
    staff = True

    def post(self, request):
        return JsonResponse({"slots": editor.calendar(payload(request))})


class Editor(ExhibitionView):
    staff = True

    def post(self, request):
        data = editor.editor_data(request.POST.get("data", ""))
        try:
            show = editor.save(request.user, data, request.FILES)
        except editor.ReviewChanged as error:
            return JsonResponse({"impact": error.impact}, status=409)
        return JsonResponse({"id": show.pk, "revision": show.revision})


class ImageView(ExhibitionView):
    def get(self, request, pk, position):
        show = queries.exhibitions(request.user.is_staff).get(pk=pk)
        photo = show.images.get(position=position)
        return FileResponse(photo.image.open("rb"), content_type="image/jpeg")

    def post(self, request, pk, position):
        images.set_image(
            request.user, pk, position, request.FILES.get("image"),
            request.POST.get("alt_it", ""), request.POST.get("alt_en", ""), focus=request.POST,
        )
        return JsonResponse({"position": position}, status=201)

    def delete(self, request, pk, position):
        images.set_image(request.user, pk, position, remove=True)
        return JsonResponse({"status": "deleted"})
