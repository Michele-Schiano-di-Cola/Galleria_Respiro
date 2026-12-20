from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils import timezone

from . import exports, queries
from .permissions import staff_only


@staff_only
def live(request):
    return JsonResponse(queries.live(request.LANGUAGE_CODE))


@staff_only
def report(request, financial=False, output="json"):
    language = request.LANGUAGE_CODE
    try:
        result = queries.report(request.GET, language, financial)
    except ValidationError as error:
        return JsonResponse({"error": error.messages[0]}, status=400)
    if output == "json":
        return JsonResponse(result)
    return exports.download(result, financial, language, output, timezone.localdate())
