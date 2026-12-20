from decimal import Decimal

from django.db.models import F
from django.shortcuts import render
from django.utils import timezone
from django.utils.formats import date_format

from bookings.queries import ONLINE_NOTICE
from exhibitions.models import Exhibition
from exhibitions.queries import available_slots, exhibitions, state


def date_range(start, end):
    if start == end:
        return date_format(end, "j F Y")
    pattern = "j F Y" if start.year != end.year else "j F" if start.month != end.month else "j"
    return f"{date_format(start, pattern)} – {date_format(end, 'j F Y')}"


def programme(language, now, include_past=False):
    shows = exhibitions().filter(status=Exhibition.Status.PUBLISHED)
    if not include_past:
        shows = shows.filter(last_slot__gt=now)
    upcoming, past = [], []
    for show in shows:
        translations = {item.language: item for item in show.translations.all()}
        content = translations.get(language) or translations["it"]
        artists = show.artists
        separator = " and " if language == "en" else " e "
        show.artist_names = separator.join([", ".join(artists[:-1]), artists[-1]]) if len(artists) > 1 else "".join(artists)
        show.title = content.title
        show.description = content.description
        show.dates = date_range(show.start_date, show.end_date)
        show.phase = state(show, now)
        show.cover = next(iter(show.images.all()), None)
        if show.phase == "finished":
            past.append(show)
        else:
            upcoming.append(show)
    return upcoming, past[::-1]


def home(request):
    shows, past = programme(request.LANGUAGE_CODE, timezone.now(), include_past=True)
    return render(request, "welcome.html", {"shows": shows, "past": past})


def plan_visit(request):
    now = timezone.now()
    shows, _ = programme(request.LANGUAGE_CODE, now)
    offers = {show.pk: show for show in shows}
    for show in shows:
        show.days = []
        show.full_price = Decimal(show.price_cents) / 100
        show.reduced_price = Decimal(show.reduced_price_cents) / 100
    slots = available_slots(offers.keys(), now)
    for show_id, start in slots.values_list("exhibition_id", "starts_at"):
        days = offers[show_id].days
        day = timezone.localdate(start)
        if not days or days[-1] != day:
            days.append(day)
    return render(request, "plan_visit.html", {"shows": shows})
