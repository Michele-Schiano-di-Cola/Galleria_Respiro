import csv
from io import BytesIO

from django.http import HttpResponse
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.platypus import Paragraph
from reportlab.lib.styles import ParagraphStyle
from xml.sax.saxutils import escape
from reportlab.pdfgen.canvas import Canvas

LABELS = {
    "days": ("Giorni di apertura", "Opening days"),
    "visitors": ("Ingressi registrati", "Admissions"),
    "daily_average": ("Media giornaliera", "Daily average"),
    "booking_rate": ("Tasso di prenotazione", "Booking rate"),
    "occupancy_rate": ("Occupazione effettiva", "Actual occupancy"),
    "absence_rate": ("Mancate presentazioni", "No-show rate"),
    "digital_rate": ("Prenotazioni online", "Online booking share"),
    "revenue": ("Incassi registrati", "Recorded revenue"),
    "potential": ("Incassi potenziali", "Potential revenue"),
    "average_revenue": ("Incasso per visitatore", "Revenue per visitor"),
    "full": ("Biglietti interi", "Full tickets"),
    "reduced": ("Biglietti ridotti", "Reduced tickets"),
    "free": ("Biglietti gratuiti", "Free tickets"),
    "cash": ("Contanti", "Cash"), "card": ("Carta", "Card"),
    "other": ("Altro", "Other"), "unknown": ("Non specificato", "Unspecified"),
}


def formatted(key, value, english):
    if value is None:
        return "—"
    if key in ("revenue", "potential", "average_revenue", "cash", "card", "other", "unknown"):
        text = f"{value / 100:.2f} €"
    elif key.endswith("_rate"):
        text = f"{value:.2f}%"
    elif key == "daily_average":
        text = f"{value:.2f}"
    else:
        text = str(value)
    return text if english else text.replace(".", ",")


def safe_cell(value):
    clean = " ".join(str(value).split())
    return "'" + clean if clean.startswith(("=", "+", "-", "@")) else clean


def download(result, financial, language, output, today):
    english = language == "en"
    shows = result["results"]
    names = [safe_cell(show["name"]) for show in shows]
    title = ("Analisi economica", "Financial report")[english] if financial else ("Statistiche mostre", "Exhibition statistics")[english]
    period = ("Tutto il periodo", "All dates")[english]
    if result["start"]:
        period = f'{result["start"]:%d/%m/%Y} - {result["end"]:%d/%m/%Y}'
    rows = []
    for key in shows[0]["metrics"]:
        rows.append([LABELS[key][english]] + [formatted(key, s["metrics"][key], english) for s in shows])
    if financial:
        for key in ("cash", "card", "other", "unknown"):
            rows.append([LABELS[key][english], formatted(key, shows[0]["methods"].get(key, 0), english)])
    heading = ("Indicatore", "Metric")[english]
    if output == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response.write("\ufeff")
        writer = csv.writer(response, delimiter=";")
        writer.writerows([["Galleria Respiro", title], [period, today.strftime("%d/%m/%Y")], [heading, *names], *rows])
    else:
        stream = BytesIO()
        pdf = Canvas(stream, pagesize=A4)
        pdf.setTitle(title)
        width, height = A4
        ink, accent = "#143A37", "#13695A"

        def line(x, y, text, size=11, font="Helvetica", color=ink, right=False):
            pdf.setFillColor(HexColor(color))
            pdf.setFont(font, size)
            (pdf.drawRightString if right else pdf.drawString)(x, height - y, text)

        pdf.setFillColor(HexColor(ink))
        pdf.rect(0, height - 90, width, 90, fill=1, stroke=0)
        line(38, 55, "Galleria Respiro", 23, "Times-Roman", "#FFFFFF")
        line(width - 38, 53, today.strftime("%d/%m/%Y"), 11, "Helvetica", "#FFFFFF", True)
        line(38, 149, title, 28, "Times-Roman")
        line(38, 177, period, 12, "Helvetica-Bold", accent)
        for i, name in enumerate(names):
            line(38, 218 + i * 55, chr(65 + i), 12, "Helvetica-Bold", accent)
            style = ParagraphStyle("title", fontName="Helvetica", fontSize=10, leading=12,
                                   textColor=HexColor(ink), wordWrap="CJK")
            paragraph = Paragraph(escape(name), style)
            _, text_height = paragraph.wrap(484, 54)
            paragraph.drawOn(pdf, 66, height - 208 - i * 55 - text_height)
        for i, row in enumerate([[heading, *["AB"[k] for k in range(len(names))]], *rows]):
            top = 322 + i * 37
            pdf.setFillColor(HexColor(ink if not i else "#EDF4F1" if i % 2 else "#FFFFFF"))
            pdf.rect(37, height - top - 37, width - 74, 37, fill=1, stroke=0)
            for j, value in enumerate(row):
                x = 50 if not j else width - 50 - (len(row) - 1 - j) * 137
                line(x, top + 23, value, 11, "Helvetica-Bold" if not i or j else "Helvetica", ink if i else "#FFFFFF", bool(j))
        line(38, 786, ("Importi in euro" if financial else "Dati per data di visita") if not english else (
            "Amounts in euros" if financial else "By date of visit"
        ), 10, color=accent)
        line(width - 38, 786, "1 / 1", 10, right=True)
        pdf.save()
        response = HttpResponse(stream.getvalue(), content_type="application/pdf")
    section = "finance" if financial else "statistics"
    response["Content-Disposition"] = f'attachment; filename="respiro-{section}-{today}.{output}"'
    return response
