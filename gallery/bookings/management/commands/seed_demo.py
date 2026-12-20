import csv
import json
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from bookings.models import Booking, Movement
from exhibitions.forms import apply_fields, validate_publication
from exhibitions.images import normalized_image
from exhibitions.models import Exhibition, ExhibitionImage, TimeSlot
from exhibitions.schedule import generate_slots
from exhibitions.services import save_content

DATA = Path(__file__).resolve().parents[2] / "demo"
STAFF = ("head", "admin1", "admin2", "admin3")
DEMO_USERS = (*STAFF, "visitor_001", "visitor_200")


def accounts(password, joined):
    users = {}
    for key in (*STAFF, *(f"visitor_{n:03}" for n in range(1, 201))):
        user = User(
            email=f"{key}@example.test", first_name=key.split("_")[0].title(),
            last_name=key.split("_")[1] if "_" in key else "Respiro",
            is_staff=key in STAFF, is_superuser=key == "head", date_joined=joined,
        )
        user.set_password(password if key in DEMO_USERS else None)
        users[key] = user
    User.objects.bulk_create(list(users.values()))
    return users


def exhibitions(events, folder, saved):
    slots = {}
    for event in events:
        show = Exhibition()
        translations = apply_fields(show, event["exhibition"])
        save_content(show, translations)
        for item in event["images"]:
            content = normalized_image(ContentFile((folder / item["file"]).read_bytes()))
            photo = ExhibitionImage(
                exhibition=show, position=item["position"],
                alt_it=item["alt_it"], alt_en=item["alt_en"],
                focus_x=item.get("focus_x", 50), focus_y=item.get("focus_y", 50),
            )
            photo.image.save(content.name, content, save=False)
            saved.append(photo.image)
            photo.save()
        validate_publication(show, translations)
        show.status = Exhibition.Status.PUBLISHED
        show.save(update_fields=["status"])
        for slot in generate_slots(show):
            slots[event["key"], slot.starts_at.isoformat(timespec="minutes")[:16]] = slot
    TimeSlot.objects.bulk_create(list(slots.values()))
    return slots


def load_bookings(rows, users, slots, reference):
    bookings, movements, creation_times, movement_times = [], [], [], []
    reserved = Counter()
    active = set()
    for i, row in enumerate(rows):
        slot = slots[row["event"], row["local_start"]]
        show = slot.exhibition
        holder = row["holder"]
        guest = holder.startswith("guest_")
        cancelled = row["outcome"] == "cancelled"
        visited = row["outcome"] == "visited"
        entry = slot.starts_at + timedelta(minutes=2 + i % 10)
        cutoff = min(reference, slot.starts_at - timedelta(days=1))
        created = entry - timedelta(minutes=1) if guest else cutoff - timedelta(minutes=i)
        if cancelled:
            created = reference - timedelta(days=52, hours=i)
        booking = Booking(
            slot=slot, user=None if guest else users[holder],
            guest_name=holder.replace("_", " ").title() if guest else "",
            full_count=int(row["full_count"]), reduced_count=int(row["reduced_count"]),
            free_count=int(row["free_count"]), unit_price_cents=show.price_cents,
            reduced_price_cents=show.reduced_price_cents, terms_accepted_at=created,
            cancelled_at=created + timedelta(minutes=30) if cancelled else None,
            cancelled_by_visitor=cancelled, payment_method=row["payment_method"],
            payment_verified_at=entry if visited else None,
        )
        size = booking.full_count + booking.reduced_count + booking.free_count
        if not cancelled:
            key = (show.pk, holder)
            reserved[slot.pk] += size
            if key in active or reserved[slot.pk] > slot.capacity:
                raise CommandError(f"Invalid allocation for {holder}")
            active.add(key)
        if (booking.total_cents if visited else 0) != int(row["revenue_cents"]):
            raise CommandError(f"Invalid revenue for {holder}")
        bookings.append(booking)
        creation_times.append(created)
        if visited:
            departure = slot.ends_at - timedelta(minutes=1 + i % 9)
            if slot.exit_by > slot.ends_at and i % 5 == 0:
                departure += timedelta(minutes=25)
            for direction, instant in [(Movement.Direction.ENTRY, entry), (Movement.Direction.EXIT, departure)]:
                movements.append(Movement(
                    booking=booking, staff=users[f"admin{1 + i % 3}"], direction=direction, people=size,
                ))
                movement_times.append(instant)
    save_history(Booking, bookings, "created_at", creation_times)
    save_history(Movement, movements, "recorded_at", movement_times)


def save_history(model, records, field, times):
    model.objects.bulk_create(records)
    for record, instant in zip(records, times, strict=True):
        setattr(record, field, instant)
    model.objects.bulk_update(records, [field])


class Command(BaseCommand):
    help = "Load the December 2026 gallery demonstration into an empty local database."

    def add_arguments(self, parser):
        parser.add_argument(
            "--images", type=Path, default=DATA / "images",
            help="Override the directory containing the eight demo images.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Demo data requires local debug mode.")
        folder = options["images"]
        data = json.loads((DATA / "exhibitions.json").read_text(encoding="utf-8"))
        reference = timezone.make_aware(datetime.fromisoformat(data["as_of"]))
        saved = []
        password = token_urlsafe(16)
        try:
            with transaction.atomic():
                if User.objects.filter(email="head@example.test").exists() and Exhibition.objects.exists():
                    self.stdout.write("Demo already present. No changes.")
                    return
                if User.objects.exists() or Exhibition.objects.exists():
                    raise CommandError("An empty database is required. Existing data was preserved.")
                for event in data["events"]:
                    for item in event["images"]:
                        if not (folder / item["file"]).is_file():
                            raise CommandError(f'Missing image: {item["file"]}')
                users = accounts(password, reference - timedelta(days=120))
                slots = exhibitions(data["events"], folder, saved)
                with (DATA / "bookings.csv").open(encoding="utf-8", newline="") as stream:
                    load_bookings(csv.DictReader(stream), users, slots, reference)
        except Exception:
            for image in saved:
                image.storage.delete(image.name)
            raise
        self.stdout.write(f"Demo loaded. {len(slots)} slots, {Booking.objects.count()} bookings.")
        self.stdout.write(" ".join(f"{key}@example.test" for key in DEMO_USERS))
        self.stdout.write(f"Local demo password: {password}")
