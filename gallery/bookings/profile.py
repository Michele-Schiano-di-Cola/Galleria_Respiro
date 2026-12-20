from decimal import Decimal

from django.utils import timezone

from exhibitions.views import published

from . import queries, records
from .models import Notification


STATES = {
    "confirmed": ("Confermata", "Confirmed"),
    "in_progress": ("In corso", "In progress"),
    "checked_in": ("Ingresso registrato", "Checked in"),
    "overdue": ("Oltre l’orario", "Overdue"),
    "completed": ("Visita effettuata", "Visited"),
    "no_show": ("Mancata presentazione", "No-show"),
    "cancelled_by_visitor": ("Annullata da te", "Cancelled by you"),
    "cancelled_by_gallery": ("Annullata dalla galleria", "Cancelled by the gallery"),
}


def visitor_bookings(user, language, now, history):
    rows = queries.personal(user).order_by("-slot__starts_at" if history else "slot__starts_at")
    bookings = []
    for row in rows:
        item = records.details(row, language, now, False)
        if item["history"] != history:
            continue
        item["status"] = STATES[item["state"]][language == "en"]
        item["total"] = Decimal(item["total_cents"]) / 100
        item["paid"] = bool(row.payment_verified_at)
        item["deadline"] = item["starts_at"] - queries.ONLINE_NOTICE
        item["full_price"] = Decimal(item["price_cents"]) / 100
        item["reduced_price"] = Decimal(item["reduced_price_cents"]) / 100
        artists = row.slot.exhibition.artists
        separator = " and " if language == "en" else " e "
        item["artist_names"] = separator.join([", ".join(artists[:-1]), artists[-1]]) if len(artists) > 1 else "".join(artists)
        bookings.append(item)
    return bookings


def profile_context(user, language, tab):
    now = timezone.now()
    notices = Notification.objects.filter(booking__user=user)
    context = {"tab": tab, "unread": notices.filter(read_at=None).count()}
    if tab == "settings":
        return context
    bookings = visitor_bookings(user, language, now, tab == "history")
    if tab == "notifications":
        active = {item["booking_code"] for item in bookings}
        context["notices"] = [
            notice | {"active": notice["booking_code"] in active}
            for notice in queries.notification_data(user, language)
        ]
        context["rates"] = [item for item in bookings if item["price_notice"]]
        return context
    ids = {item["exhibition_id"] for item in bookings}
    shows = {show.pk: show for show in published().filter(pk__in=ids)}
    for item in bookings:
        show = shows.get(item["exhibition_id"])
        item["show"] = show
        if show:
            photos = list(show.images.all())
            show.cover = photos[1] if len(photos) > 1 and not item["history"] else next(iter(photos), None)
    context["bookings"] = bookings
    return context
