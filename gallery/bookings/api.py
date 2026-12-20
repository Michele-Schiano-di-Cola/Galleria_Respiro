from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .models import Notification
from .queries import notification_data


@never_cache
@require_GET
def notifications(request):
    if not request.user.is_authenticated:
        return JsonResponse({"error": "authentication_required"}, status=401)
    results = notification_data(request.user, request.LANGUAGE_CODE)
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
