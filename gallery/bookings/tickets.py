import re
from io import BytesIO
from xml.etree import ElementTree

import qrcode
from django.conf import settings
from django.utils import timezone
from reportlab.graphics import renderPDF
from reportlab.graphics.shapes import Drawing, Group
from reportlab.graphics.svgpath import SvgPath
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A5
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase.pdfmetrics import getRegisteredFontNames, registerFont, stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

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


def draw_logo(pdf, x, top):
    logo = ElementTree.parse(settings.BASE_DIR / "static/images/logo-white.svg").getroot()
    drawing = Drawing(373, 137)
    drawing.translate(5, 131)
    drawing.scale(1, -1)
    for layer in logo:
        group = Group()
        transform = layer.get("transform")
        if transform:
            dx, dy, sx, sy = map(float, re.findall(r"-?\d+(?:\.\d+)?", transform))
            group.translate(dx, dy)
            group.scale(sx, sy)
        for path in layer:
            shape = SvgPath(path.get("d"), strokeColor=None, fillColor=HexColor(logo.get("fill")))
            offset = path.get("transform")
            if offset:
                shape = Group(shape)
                shape.translate(*map(float, offset[10:-1].split()))
            group.add(shape)
        drawing.add(group)
    pdf.saveState()
    pdf.translate(x, top - 137 * 0.32)
    pdf.scale(0.32, 0.32)
    renderPDF.draw(drawing, pdf, 0, 0)
    pdf.restoreState()


def ticket_pdf(booking, language):
    output = BytesIO()
    font = "DMSans"
    if font not in getRegisteredFontNames():
        registerFont(TTFont(font, str(settings.BASE_DIR / "static/fonts/DMSans.ttf")))
    pdf = Canvas(output, pagesize=A5, initialFontName=font)
    pdf.setTitle("Galleria Respiro")
    width, height = A5
    blue, ink, muted = "#1034A6", "#171C2B", "#505D74"
    white = "#FFFFFF"
    left, right = 26, width - 26
    slot = booking.slot
    start, end, limit = [timezone.localtime(value) for value in (slot.starts_at, slot.ends_at, slot.exit_by)]

    def tr(it, en):
        return it if language == "it" else en

    def money(amount):
        value = f"{amount / 100:.2f}"
        return value.replace(".", ",") + " €" if language == "it" else "€" + value

    def text(x, y, value, size=11, color=ink, *, strong=False, align_right=False):
        if align_right:
            x -= stringWidth(value, font, size)
        pdf.saveState()
        pdf.setFillColor(HexColor(color))
        label = pdf.beginText(x, height - y)
        label.setFont(font, size)
        if strong:
            pdf.setStrokeColor(HexColor(color))
            pdf.setLineWidth(size * 0.026)
            label.setTextRenderMode(2)
        label.textOut(value)
        pdf.drawText(label)
        pdf.restoreState()

    def line(y):
        pdf.setStrokeColor(HexColor("#D5DCE9"))
        pdf.setLineWidth(0.7)
        pdf.line(left, height - y, right, height - y)

    pdf.setFillColor(HexColor(blue))
    pdf.rect(0, height - 76, width, 76, stroke=0, fill=1)
    draw_logo(pdf, left - 2, height - 16)
    text(right, 32, tr("NAPOLI", "NAPLES"), 10, white, strong=True, align_right=True)
    text(right, 51, tr("Spazio alle opere. Tempo allo sguardo.", "Space for art. Time to look."), 10, white, align_right=True)
    text(left, 101, tr("PRENOTAZIONE", "RESERVATION"), 9, blue, strong=True)
    title = title_for(booking, language)
    size = 23
    while size > 10 and (len(simpleSplit(title, font, size, right - left)) > 2
                         or any(stringWidth(word, font, size) > right - left for word in title.split())):
        size -= 1
    lines = simpleSplit(title, font, size, right - left)
    for index, value in enumerate(lines[:2]):
        if index == 1 and len(lines) > 2:
            value += "…"
        while stringWidth(value, font, size) > right - left:
            value = value[:-2] + "…"
        text(left, 129 + index * 25, value, size, blue)

    line(168)
    text(left, 188, tr("DATA DELLA VISITA", "VISIT DATE"), 9, muted, strong=True)
    text(left, 209, start.strftime("%d/%m/%Y"), 16, strong=True)
    text(222, 188, tr("TURNO", "TIME SLOT"), 9, muted, strong=True)
    text(222, 209, f"{start:%H:%M} – {end:%H:%M}", 16, strong=True)
    text(left, 233, tr("BRACCIALETTO", "WRISTBAND"), 9, muted, strong=True)
    pdf.setFillColor(HexColor(COLORS[slot.wristband_color][1]))
    pdf.circle(33, height - 248, 6, stroke=1, fill=1)
    text(47, 253, wristband(slot, language), 13, strong=True)
    text(222, 233, tr("USCITA ENTRO", "LEAVE BY"), 9, muted, strong=True)
    text(222, 253, limit.strftime("%H:%M"), 15, strong=True)
    line(269)
    text(left, 289, tr("BIGLIETTI", "TICKETS"), 9, muted, strong=True)
    text(right, 289, str(booking.party_size), 11, strong=True, align_right=True)
    row_y = 309
    for label, count, rate in (
        (tr("Intero", "Full"), booking.full_count, booking.unit_price_cents),
        (tr("Ridotto", "Reduced"), booking.reduced_count, booking.reduced_price_cents),
        (tr("Gratuito", "Free"), booking.free_count, 0),
    ):
        if count <= 0:
            continue
        text(left, row_y, f"{count}  ×  {label}")
        text(right, row_y, money(count * rate), align_right=True)
        row_y += 18
    total_y = row_y + 34
    pdf.setFillColor(HexColor(blue))
    pdf.rect(left, height - total_y, right - left, 38, stroke=0, fill=1)
    total = tr("Totale da pagare in galleria", "Total payable at the gallery")
    if booking.payment_verified_at:
        total = tr("Totale verificato in galleria", "Total verified at the gallery")
    text(left + 12, total_y - 15, total, 12, white, strong=True)
    text(right - 12, total_y - 14, money(booking.total_cents), 16, white, strong=True, align_right=True)
    pdf.drawImage(ImageReader(BytesIO(qr_png(booking))), 13, height - 534, 127, 127)
    text(157, 432, tr("ALL’INGRESSO", "AT THE ENTRANCE"), 9, blue, strong=True)
    instructions = tr(
        "Mostra il codice al personale. Per riduzioni e gratuità presenta i documenti richiesti. Conserva il codice per l’uscita.",
        "Show this code to staff. Bring proof of eligibility for reduced or free tickets. Keep the code for check-out.",
    )
    for i, row in enumerate(simpleSplit(instructions, font, 11, right - 157)):
        text(157, 454 + 15 * i, row)
    line(544)
    text(left, 563, tr("CODICE", "CODE"), 9, blue, strong=True)
    text(right, 563, str(booking.booking_code), 10, align_right=True)
    text(left, 582, tr("La prenotazione non costituisce ricevuta di pagamento.", "This reservation is not a payment receipt."), 9, muted)
    pdf.showPage()
    pdf.save()
    return output.getvalue()
