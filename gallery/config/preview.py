from django.core.paginator import Paginator
from django.shortcuts import render


def components(request):
    pages = Paginator(["Galleria Respiro", "Un sole in sala", "Di fronte a Vincent"], 1)
    return render(request, "components/preview.html", {
        "page_obj": pages.get_page(request.GET.get("page")),
        "layout": "base_staff.html" if request.GET.get("staff") else "base_public.html",
    })
