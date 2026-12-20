from django.shortcuts import render

from .permissions import staff_only
from .queries import titles


@staff_only
def dashboard(request, financial=False):
    return render(request, "dashboard/index.html", {
        "financial": financial,
        "exhibitions": titles(request.LANGUAGE_CODE).items(),
    })
