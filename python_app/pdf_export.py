"""Printable contract and management reports with embedded Ukrainian fonts."""
import os
from datetime import date
from decimal import Decimal
from html import escape
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont, TTFError
from reportlab.platypus import CondPageBreak, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

REGULAR = "PawnshopSans"
BOLD = "PawnshopSansBold"
INK = colors.HexColor("#172841")
MUTED = colors.HexColor("#48596A")
RULE = colors.HexColor("#DCE3EA")


def register_fonts():
    if {REGULAR, BOLD}.issubset(pdfmetrics.getRegisteredFontNames()):
        return
    folders = (
        os.environ.get("PAWNSHOP_PDF_FONTS"),
        "/usr/share/fonts/truetype/dejavu",
        "/usr/share/fonts/dejavu-sans-fonts",
    )
    for folder in folders:
        if not folder:
            continue
        regular = Path(folder) / "DejaVuSans.ttf"
        bold = Path(folder) / "DejaVuSans-Bold.ttf"
        if regular.is_file() and bold.is_file():
            try:
                pdfmetrics.registerFont(TTFont(REGULAR, str(regular)))
                pdfmetrics.registerFont(TTFont(BOLD, str(bold)))
                return
            except (OSError, TTFError):
                continue
    raise ValueError("Для PDF потрібні шрифти DejaVu Sans. Установи їх або задай PAWNSHOP_PDF_FONTS.")


def text_style(name, **options):
    return ParagraphStyle(name, fontName=REGULAR, fontSize=10, leading=15, textColor=INK, **options)


def paragraph(value, style):
    return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)


def build_table(rows, widths, *, has_header):
    normal = text_style("Cell", splitLongWords=True)
    strong = ParagraphStyle("CellHeader", parent=normal, fontName=BOLD)
    content = [
        [paragraph(value, strong if row == 0 and has_header else normal) for value in fields]
        for row, fields in enumerate(rows)
    ]
    grid = LongTable(content, colWidths=widths, repeatRows=int(has_header), splitInRow=1, hAlign="LEFT")
    settings = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 0), (-1, -1), .45, RULE),
    ]
    if has_header:
        settings.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFF3F7")))
    grid.setStyle(TableStyle(settings))
    return grid


def uah(value):
    return f"{Decimal(str(value)):,.2f}".replace(",", " ").replace(".", ",") + " грн"


def rate_text(value):
    return f"{(Decimal(str(value)) * 100).normalize():f}".replace(".", ",") + " %"


def section(title, *, keep_with_next=True):
    return Paragraph(
        escape(title),
        ParagraphStyle("Section", fontName=BOLD, fontSize=13, leading=18, textColor=INK,
                       spaceBefore=16, spaceAfter=5, keepWithNext=keep_with_next),
    )


def write_pdf(path, title, subtitle, content):
    layout = BytesIO()
    doc = SimpleDocTemplate(layout, pagesize=A4, leftMargin=44, rightMargin=44, topMargin=42, bottomMargin=48,
                            title=title, author="Ломбард")
    heading = ParagraphStyle("Title", fontName=BOLD, fontSize=20, leading=28, textColor=INK, spaceAfter=4)
    note = ParagraphStyle("Subtitle", fontName=REGULAR, fontSize=10, leading=15, textColor=MUTED)
    content = [paragraph(title, heading), paragraph(subtitle, note), *content]

    def footer(canvas, document):
        canvas.saveState()
        canvas.setStrokeColor(RULE)
        canvas.line(50, 36, A4[0] - 50, 36)
        canvas.setFont(REGULAR, 9)
        canvas.setFillColor(MUTED)
        canvas.drawString(50, 22, "Ломбард")
        canvas.drawRightString(A4[0] - 50, 22, f"Сторінка {document.page}")
        canvas.restoreState()

    doc.build(content, onFirstPage=footer, onLaterPages=footer)
    destination = Path(path)
    temp_path = None
    try:
        with NamedTemporaryFile(dir=destination.parent, prefix=".pawnshop-", suffix=".pdf", delete=False) as tmp:
            temp_path = Path(tmp.name)
            tmp.write(layout.getbuffer())
        temp_path.replace(destination)
    except OSError:
        raise ValueError("Не вдалося зберегти PDF. Перевір доступ до обраної папки.") from None
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def write_contract(path, contract, category, state, details):
    register_fonts()
    pledge = contract.pledge
    client = pledge.client
    initial_due = date.fromordinal(contract.issuedOn + contract.termDays)
    content = [
        section("Клієнт"),
        build_table([("ПІБ", client.fullName), ("Документ", client.document), ("Контакт", client.contact)],
                    (174, 320), has_header=False),
        section("Застава"),
        build_table([("Категорія", category), ("Оцінка", uah(pledge.appraise())),
                     ("Максимальна сума позики", uah(pledge.maxLoan())), *details],
                    (174, 320), has_header=False),
        section("Умови договору"),
        build_table([("Сума позики", uah(contract.principal)),
                     ("Дата оформлення", date.fromordinal(contract.issuedOn)),
                     ("Строк", f"{contract.termDays} дн."),
                     ("Початкова дата завершення", initial_due),
                     ("Денна ставка", rate_text(contract.dailyRate)),
                     ("Пільговий період", f"{contract.graceDays} дн."),
                     ("Пеня за день прострочення", rate_text(contract.penaltyRate)),
                     ("Поточна дата завершення", date.fromordinal(contract.dueDate)),
                     ("Стан застави", state)], (174, 320), has_header=False),
        Spacer(1, 13),
        paragraph("Відсотки й пеня обчислюються за правилами навчальної моделі застосунку.", text_style("Note")),
    ]
    write_pdf(path, f"Договір позики під заставу № {contract.id}", "Навчальний примірник", content)


def write_reports(path, summary, category_names):
    register_fonts()
    content = [section("Поточний портфель застав")]
    if summary.portfolio:
        rows = [("Категорія", "Кількість", "Сума позик", "Оцінка застав")]
        for code, totals in summary.portfolio.items():
            rows.append((category_names[code], totals["count"], uah(totals["principal"]), uah(totals["appraisal"])))
        content.append(build_table(rows, (176, 78, 120, 120), has_header=True))
    else:
        content.append(paragraph("Портфель порожній.", text_style("EmptyPortfolio")))

    title = f"Прострочені договори на {summary.end:%Y-%m-%d}"
    if summary.overdue:
        rows = [("Номер договору", "Днів прострочення", "Пеня")]
        rows.extend((row["contract_id"], row["days"], uah(row["penalty"])) for row in summary.overdue)
        content.extend([CondPageBreak(105), section(title, keep_with_next=False),
                        build_table(rows, (160, 174, 160), has_header=True)])
    else:
        content.extend([section(title),
                        paragraph("Прострочених договорів на цю дату немає.", text_style("EmptyOverdue"))])

    content.extend([section("Дохід за період"),
                    paragraph(f"Сплачені відсотки та пеня — {uah(summary.income)}.", text_style("Income"))])
    write_pdf(path, "Звіти ломбарду", f"Період доходу {summary.start:%Y-%m-%d} – {summary.end:%Y-%m-%d}", content)
