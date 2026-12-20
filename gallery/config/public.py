from django.shortcuts import render
from django.utils import timezone

from exhibitions.queries import available_slots
from exhibitions.views import programme


def home(request):
    shows, past = programme(request.LANGUAGE_CODE, timezone.now(), include_past=True)
    return render(request, "welcome.html", {"shows": shows, "past": past})


def plan_visit(request):
    now = timezone.now()
    shows, _ = programme(request.LANGUAGE_CODE, now)
    offers = {show.pk: show for show in shows}
    for show in shows:
        show.days = []
    slots = available_slots(offers.keys(), now)
    for show_id, start in slots.values_list("exhibition_id", "starts_at"):
        days = offers[show_id].days
        day = timezone.localdate(start)
        if not days or days[-1] != day:
            days.append(day)
    return render(request, "plan_visit.html", {"shows": shows})
