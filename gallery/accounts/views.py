from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET


@never_cache
@require_GET
def management(request):
    if not request.user.is_staff:
        raise PermissionDenied
    return render(request, "accounts/management.html")


@never_cache
@require_GET
def access(request, mode):
    if request.user.is_authenticated:
        return redirect("dashboard:overview" if request.user.is_staff else "visits")
    return render(request, "accounts/access.html", {"mode": mode})
