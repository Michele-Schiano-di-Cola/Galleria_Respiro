import json
from decimal import Decimal
from functools import cache

from django.conf import settings
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.formats import date_format

from dashboard.permissions import staff_only

from .models import Exhibition
from .queries import available_slots, exhibitions, state


@staff_only
def management(request):
    return render(request, "exhibitions/management.html")


def date_range(start, end):
    if start == end:
        return date_format(end, "j F Y")
    pattern = "j F Y" if start.year != end.year else "j F" if start.month != end.month else "j"
    return f"{date_format(start, pattern)} – {date_format(end, 'j F Y')}"


def present(show, language, now):
    translations = {item.language: item for item in show.translations.all()}
    content = translations.get(language) or translations["it"]
    artists = show.artists
    separator = " and " if language == "en" else " e "
    show.artist_names = separator.join([", ".join(artists[:-1]), artists[-1]]) if len(artists) > 1 else "".join(artists)
    show.title = content.title
    show.original_title = translations["it"].title
    show.description = content.description
    show.theme = content.theme.partition(" · ")[0]
    show.dates = date_range(show.start_date, show.end_date)
    show.phase = state(show, now)
    show.cover = next(iter(show.images.all()), None)
    show.full_price = Decimal(show.price_cents) / 100
    show.reduced_price = Decimal(show.reduced_price_cents) / 100
    return show


def published():
    return exhibitions().filter(status=Exhibition.Status.PUBLISHED)


def programme(language, now, include_past=False):
    shows = published()
    if not include_past:
        shows = shows.filter(last_slot__gt=now)
    upcoming, past = [], []
    for show in shows:
        present(show, language, now)
        if show.phase == "finished":
            past.append(show)
        else:
            upcoming.append(show)
    return upcoming, past[::-1]


@cache
def editorial_content():
    path = settings.BASE_DIR / "bookings" / "demo" / "exhibitions.json"
    events = json.loads(path.read_text(encoding="utf-8"))["events"]
    return {event["exhibition"]["translations"]["it"]["title"]: event for event in events}


def catalogue(request):
    shows, past = programme(request.LANGUAGE_CODE, timezone.now(), include_past=True)
    upcoming = [show for show in shows if show.phase == "scheduled"]
    options = {
        "all": shows + past,
        "current": [show for show in shows if show.phase == "ongoing"],
        "upcoming": upcoming,
        "past": past,
    }
    selected = request.GET.get("filter", "all")
    if selected not in options:
        selected = "all"
    return render(request, "exhibitions/catalogue.html", {
        "shows": options[selected],
        "selected": selected,
        "upcoming": upcoming,
    })


def photos_for(show, language, event):
    credits = {(item["alt_it"], item["alt_en"]): item for item in event.get("images", [])}
    photos = []
    for image in show.images.all():
        metadata = credits.get((image.alt_it, image.alt_en), {})
        photos.append({
            "position": image.position, "focus_x": image.focus_x, "focus_y": image.focus_y,
            "alt": image.alt_en if language == "en" else image.alt_it,
            "credit": metadata.get("credit", "").replace(" · ", ", "),
            "source": metadata.get("source"),
            "license": metadata.get("license", "") if metadata.get("license", "").startswith("CC ") else "",
        })
    return photos


def detail(request, pk):
    language = request.LANGUAGE_CODE
    now = timezone.now()
    show = present(get_object_or_404(published(), pk=pk), language, now)
    event = editorial_content().get(show.original_title, {})
    if event and event["exhibition"]["artists"] != show.artists:
        event = {}
    alternatives = published().filter(last_slot__gt=now).exclude(pk=pk)
    following = alternatives.filter(start_date__gt=show.start_date).first() or alternatives.first()
    first_slot = None
    if show.phase != "finished":
        first_slot = available_slots([pk], now).values_list("starts_at", flat=True).first()
    return render(request, "exhibitions/detail.html", {
        "show": show,
        "photos": photos_for(show, language, event),
        "context": event.get("context", {}).get(language),
        "source": event.get("source", {}).get("url"),
        "following": present(following, language, now) if following else None,
        "first_day": timezone.localdate(first_slot) if first_slot else None,
    })
