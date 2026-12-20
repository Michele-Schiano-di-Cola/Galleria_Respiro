from functools import wraps

from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


def staff_only(view):
    @never_cache
    @require_GET
    @wraps(view)
    def protected(request, *args, **kwargs):
        user = request.user
        if not user.is_active or not user.is_staff or (kwargs.get("financial") and not user.is_superuser):
            if request.path.startswith("/api/"):
                return JsonResponse({"error": "permission_denied"}, status=403)
            return render(request, "dashboard/locked.html", {"section": kwargs.get("section")}, status=403)
        return view(request, *args, **kwargs)

    return protected
