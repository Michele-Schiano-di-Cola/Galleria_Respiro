from django.shortcuts import render

from .permissions import staff_only
from .queries import titles


@staff_only
def dashboard(request, section="overview", financial=False):
    context = {"section": section, "financial": financial}
    if section != "overview":
        context["exhibitions"] = titles(request.LANGUAGE_CODE).items()
    return render(request, "dashboard/index.html", context)
