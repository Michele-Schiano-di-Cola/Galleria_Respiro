from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .models import Notification


@never_cache
@require_GET
def notifications(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "authentication_required"}, status=401)
    notices = Notification.objects.filter(booking__user=request.user).select_related(
        "booking__slot__exhibition"
    ).prefetch_related("booking__slot__exhibition__translations")
    results = []
    for notice in notices:
        slot = notice.booking.slot
        title = next(
            row.title for row in slot.exhibition.translations.all() if row.language == request.LANGUAGE_CODE
        )
        if notice.kind in ("schedule_updated", "booking_updated"):
            message = "Your visit details have changed." if request.LANGUAGE_CODE == "en" else "I dettagli della visita sono cambiati."
        elif request.LANGUAGE_CODE == "en":
            message = "The gallery has cancelled your booking."
        else:
            message = "La galleria ha annullato la tua prenotazione."
        results.append({
            "message": message, "exhibition_id": slot.exhibition_id,
            "exit_by": timezone.localtime(slot.exit_by), "letter": slot.letter,
            "wristband_color": slot.wristband_color,
            "id": notice.pk, "kind": notice.kind, "reason": notice.reason,
            "exhibition": title, "booking_code": notice.booking.booking_code,
            "starts_at": timezone.localtime(slot.starts_at), "read_at": notice.read_at,
            "created_at": notice.created_at,
        })
    return JsonResponse({"notifications": results})


@require_POST
def mark_read(request, pk):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "authentication_required"}, status=401)
    notices = Notification.objects.filter(pk=pk, booking__user=request.user)
    if not notices.exists():
        return JsonResponse({"error": "not_found"}, status=404)
    notices.filter(read_at=None).update(read_at=timezone.now())
    return JsonResponse({"status": "read"})
