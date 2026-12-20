from io import BytesIO

import qrcode
from django.utils import timezone
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A5
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit

COLORS = {
    "blue": ("Blu", "#2B64C5"), "yellow": ("Giallo", "#F8CC37"),
    "green": ("Verde", "#328157"), "red": ("Rosso", "#CA382D"),
    "purple": ("Viola", "#8252AE"), "orange": ("Arancione", "#E77724"),
    "white": ("Bianco", "#FFFFFF"), "black": ("Nero", "#121415"),
    "pink": ("Rosa", "#EF82B4"), "light_blue": ("Azzurro", "#6BB9EB"),
}


def title_for(booking, language):
    return next(row.title for row in booking.slot.exhibition.translations.all() if row.language == language)


def wristband(slot, language):
    label = COLORS[slot.wristband_color][0] if language == "it" else slot.wristband_color.replace("_", " ").title()
    return f"{slot.letter}  /  {label}"


def price_notice(booking, language):
    show = booking.slot.exhibition
    if (show.price_cents, show.reduced_price_cents) == (booking.unit_price_cents, booking.reduced_price_cents):
        return ""
    if language == "en":
        return "Prices have changed. Your original rates still apply, including for added tickets."
    return "Il listino è cambiato. Per questa prenotazione valgono le tariffe originali, anche per i biglietti aggiunti."


def qr_png(booking):
    output = BytesIO()
    qrcode.make(str(booking.booking_code), box_size=10, border=4).save(output, format="PNG")
    return output.getvalue()


def ticket_pdf(booking, language):
    output = BytesIO()
    pdf = Canvas(output, pagesize=A5)
    pdf.setTitle("Galleria Respiro")
    width, height = A5
    ink, green, muted = "#173B37", "#116A56", "#425D57"
    slot = booking.slot
    start, end, limit = [timezone.localtime(value) for value in (slot.starts_at, slot.ends_at, slot.exit_by)]

    def tr(it, en):
        return it if language == "it" else en

    def money(amount):
        value = f"{amount / 100:.2f}"
        return value.replace(".", ",") + " €" if language == "it" else "€" + value

    def text(x, y, value, size=11, face="Helvetica", color=ink, right=False):
        pdf.setFillColor(HexColor(color))
        pdf.setFont(face, size)
        draw = pdf.drawRightString if right else pdf.drawString
        draw(x, height - y, str(value))

    def line(y):
        pdf.setStrokeColor(HexColor("#CAD9D2"))
        pdf.line(26, height - y, width - 26, height - y)

    pdf.setFillColor(HexColor("#FBFAF4"))
    pdf.rect(0, 0, width, height, fill=1, stroke=0)
    pdf.setFillColor(HexColor(ink))
    pdf.rect(0, height - 69, width, 69, stroke=0, fill=1)
    text(26, 34, "Galleria Respiro", 23, "Times-Roman", "#FFFFFF")
    text(26, 51, tr("Spazio alle opere. Tempo allo sguardo.", "Space for art. Time to look."), 10, "Times-Italic", "#DBE9DC")
    text(width - 26, 34, tr("NAPOLI", "NAPLES"), 10, "Helvetica-Bold", "#FFFFFF", True)
    text(26, 93, tr("PRENOTAZIONE", "RESERVATION"), 9, "Helvetica-Bold", green)
    title = title_for(booking, language)
    size = 21
    while size > 9 and (len(simpleSplit(title, "Times-Roman", size, width - 52)) > 2
                        or any(stringWidth(word, "Times-Roman", size) > width - 52 for word in title.split())):
        size -= 1
    lines = simpleSplit(title, "Times-Roman", size, width - 52)
    for index, value in enumerate(lines[:2]):
        if index == 1 and len(lines) > 2:
            value += "..."
        while stringWidth(value, "Times-Roman", size) > width - 52:
            value = value[:-4] + "..."
        text(26, 119 + index * 23, value, size, "Times-Roman")
    line(154)
    text(26, 177, tr("DATA DELLA VISITA", "VISIT DATE"), 9, "Helvetica-Bold", muted)
    text(26, 198, start.strftime("%d/%m/%Y"), 16, "Helvetica-Bold")
    text(222, 177, tr("TURNO", "TIME SLOT"), 9, "Helvetica-Bold", muted)
    text(222, 198, f"{start:%H:%M} - {end:%H:%M}", 16, "Helvetica-Bold")
    text(26, 226, tr("BRACCIALETTO", "WRISTBAND"), 9, "Helvetica-Bold", muted)
    pdf.setFillColor(HexColor(COLORS[slot.wristband_color][1]))
    pdf.circle(33, height - 241, 6, stroke=1, fill=1)
    text(47, 246, wristband(slot, language), 13, "Helvetica-Bold")
    text(222, 226, tr("USCITA ENTRO", "LEAVE BY"), 9, "Helvetica-Bold", muted)
    text(222, 246, limit.strftime("%H:%M"), 15, "Helvetica-Bold")
    line(262)
    text(26, 284, tr("BIGLIETTI", "TICKETS"), 9, "Helvetica-Bold", muted)
    text(width - 26, 284, str(booking.party_size), 11, "Helvetica-Bold", right=True)
    for i, (label, count, rate) in enumerate([
        (tr("Intero", "Full"), booking.full_count, booking.unit_price_cents),
        (tr("Ridotto", "Reduced"), booking.reduced_count, booking.reduced_price_cents),
        (tr("Gratuito", "Free"), booking.free_count, 0),
    ]):
        text(26, 305 + i * 18, f"{count}  x  {label}")
        text(width - 26, 305 + i * 18, money(count * rate), right=True)
    line(354)
    text(26, 377, tr("Totale da pagare in galleria", "Total payable at the gallery"), 12, "Helvetica-Bold")
    text(width - 26, 377, money(booking.total_cents), 16, "Helvetica-Bold", green, True)
    pdf.drawImage(ImageReader(BytesIO(qr_png(booking))), 25, height - 526, 131, 131)
    text(173, 419, tr("ALL'INGRESSO", "AT THE ENTRANCE"), 9, "Helvetica-Bold", green)
    instructions = tr(
        "Mostra il codice al personale. Per riduzioni e gratuità presenta i documenti richiesti. Conserva il codice per l’uscita.",
        "Show this code to staff. Bring proof of eligibility for reduced or free tickets. Keep the code for check-out.",
    )
    for i, row in enumerate(simpleSplit(instructions, "Helvetica", 11, width - 200)):
        text(173, 441 + 15 * i, row)
    line(540)
    text(26, 562, tr("CODICE", "CODE"), 9, "Helvetica-Bold", muted)
    text(width - 26, 562, str(booking.booking_code), 10, "Courier", ink, True)
    text(26, 580, tr("La prenotazione non costituisce ricevuta di pagamento.", "This reservation is not a payment receipt."), 9, color=muted)
    pdf.showPage()
    pdf.save()
    return output.getvalue()
