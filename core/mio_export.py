"""File formats for a single export selection on the annual MіO page."""
from html import escape
from io import BytesIO
from pathlib import Path
from textwrap import fill
from zipfile import ZIP_DEFLATED, ZipFile

import pandas as pd

from core.exports import write_styled_excel
from core.mio_infographics import COMPLETED, INFOGRAPHICS, PLANNED

FORMATS = ("CSV", "Excel", "DOCX", "PDF")
TITLE = "Оцінка стратегічних результатів"


def build_csv(tables, year):
    files = {}
    for name, frame in tables.items():
        # Preserve codes and text, including Ukrainian characters, when opening the CSV.
        data = frame.to_csv(index=False, sep=";").encode("utf-8-sig")
        filename = name.replace("/", " і ")
        files[f"{filename}_{year}.csv"] = data
    if len(files) == 1:
        (name, data), = files.items()
        return data, name, "text/csv"
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return output.getvalue(), f"МіО_{year}_CSV.zip", "application/zip"


def build_excel(tables, context, *, infographics=None):
    if any(name in INFOGRAPHICS for name in tables):
        from core.mio_excel import build_infographic_workbook

        if infographics is None:
            raise ValueError("Infographic data is required for the selected sheets.")
        return build_infographic_workbook(tables, infographics, context)
    sheets = {name.replace("/", " і "): frame for name, frame in tables.items()}
    return write_styled_excel(sheets, freeze_first_col=1, report_context=context)


def _display(value):
    if pd.isna(value):
        return ""
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".").replace(".", ",")
    return str(value)


def _table_groups(frame):
    """Split wide tables horizontally, repeating the identifier and name."""
    columns = list(frame.columns)
    if len(columns) <= 8:
        yield columns
        return
    identifier = next((column for column in (
        "Код", "Захід", "Завдання", "Стратегічна ціль",
    ) if column in columns), columns[0])
    remainder = [column for column in columns if column != identifier]
    for index in range(0, len(remainder), 7):
        yield [identifier, *remainder[index:index + 7]]


def _document_tables(frame):
    """Resolve repeated hierarchy names once in printable measure tables."""
    if not {"Захід", "Стратегічна ціль", "Завдання"}.issubset(frame) or frame.empty:
        return ((None, frame),)
    result = frame.copy()
    measure_codes = frame["Захід"].astype(str)
    hierarchy = []
    for depth, column in enumerate(("Стратегічна ціль", "Завдання"), 1):
        codes = measure_codes.map(lambda code: ".".join(code.split(".")[:depth]) + ".")
        names = frame[column]
        result[column] = codes.where(names.notna() & names.ne(""), names)
        hierarchy.append(pd.DataFrame({"Рівень": column, "Код": codes, "Назва": names}))
    reference = pd.concat(hierarchy, ignore_index=True).drop_duplicates()
    reference = reference.loc[reference["Назва"].notna() & reference["Назва"].ne("")]
    if reference.empty:
        return ((None, result),)
    return (None, result), ("Стратегічні цілі та завдання", reference)


def _chart_png(frame):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.ticker import MaxNLocator

    chart = Figure(figsize=(9, 2.9 if len(frame) <= 9 else 4), dpi=145, layout="constrained")
    FigureCanvasAgg(chart)
    axis = chart.add_subplot()
    x = list(range(len(frame)))
    axis.bar([i - 0.19 for i in x], frame[PLANNED], width=0.38, label=PLANNED, color="#356AA9")
    axis.bar([i + 0.19 for i in x], frame[COMPLETED], width=0.38, label=COMPLETED, color="#137F78")
    axis.set_xticks(x, [fill(_display(v), 9) for v in frame.iloc[:, 0]], fontsize=7)
    axis.yaxis.set_major_locator(MaxNLocator(integer=True))
    axis.set_axisbelow(True)
    axis.grid(axis="y", alpha=0.22)
    axis.spines[["top", "right"]].set_visible(False)
    axis.set_ylim(top=max(frame[PLANNED].max(), 1) * 1.24)
    axis.legend(frameon=False, ncol=2, loc="upper right")
    buffer = BytesIO()
    chart.savefig(buffer, format="png")
    buffer.seek(0)
    return buffer


def build_docx(tables, context):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Cm(29.7), Cm(21)
    section.left_margin = section.right_margin = Cm(1.5)
    style = doc.styles["Normal"]
    style.font.name, style.font.size = "Arial", Pt(9)
    doc.add_heading(TITLE, 0)
    doc.add_paragraph(context)
    appendices = []

    def table_section(frame):
        for group, columns in enumerate(_table_groups(frame)):
            if group:
                doc.add_paragraph("Продовження таблиці")
            table = doc.add_table(rows=1, cols=len(columns))
            table.style = "Light Shading Accent 1"
            header = table.rows[0]
            header._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
            for cell, column in zip(header.cells, columns):
                cell.text = column
                shading = OxmlElement("w:shd")
                shading.set(qn("w:fill"), "032A63")
                cell._tc.get_or_add_tcPr().append(shading)
                for run in cell.paragraphs[0].runs:
                    run.font.color.rgb = RGBColor.from_string("FFFFFF")
            for row in frame[columns].itertuples(index=False, name=None):
                for cell, value in zip(table.add_row().cells, row):
                    cell.text = _display(value)

    for name, frame in tables.items():
        doc.add_heading(name, 1)
        if frame.empty:
            doc.add_paragraph("За вибраними параметрами даних немає.")
            continue
        doc.add_paragraph(f"Рядків у вибірці — {len(frame)}.")
        if name in INFOGRAPHICS:
            doc.add_picture(_chart_png(frame), width=Cm(22))
        if len(frame) > 25 or len(frame.columns) > 8:
            appendices.append((name, frame))
            doc.add_paragraph(f"Повна таблиця наведена в додатку {len(appendices)}.")
        else:
            table_section(frame)
    for number, (name, frame) in enumerate(appendices, 1):
        doc.add_page_break()
        doc.add_heading(f"Додаток {number} · {name}", 1)
        for label, part in _document_tables(frame):
            if label:
                doc.add_heading(label, 2)
            table_section(part)
    output = BytesIO()
    doc.save(output)
    return output.getvalue()


def build_pdf(tables, context):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Image, LongTable, PageBreak, Paragraph, SimpleDocTemplate, Spacer

    fonts = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    for font in ("DejaVuSans", "DejaVuSans-Bold"):
        if font not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font, str(fonts / f"{font}.ttf")))
    output = BytesIO()
    pdf = SimpleDocTemplate(output, pagesize=landscape(A4), title=TITLE,
                            leftMargin=30, rightMargin=30, topMargin=34, bottomMargin=30)
    navy = colors.HexColor("#032A63")
    normal = ParagraphStyle("Mio body", fontName="DejaVuSans", fontSize=8, leading=10)
    title = ParagraphStyle("Mio title", parent=normal, fontName="DejaVuSans-Bold",
                           fontSize=16, leading=21, textColor=navy, spaceAfter=7, keepWithNext=True)
    head = ParagraphStyle("Mio head", parent=normal, fontName="DejaVuSans-Bold", textColor=colors.white)
    flow = []

    def paragraph(value, style=normal):
        return Paragraph(escape(_display(value)).replace("\n", "<br/>"), style)

    for name, frame in tables.items():
        if flow:
            flow.append(PageBreak())
        flow += [paragraph(name, title), paragraph(context), Spacer(1, 13)]
        if frame.empty:
            flow.append(paragraph("За вибраними параметрами даних немає."))
            continue
        if name in INFOGRAPHICS:
            flow += [Image(_chart_png(frame), width=pdf.width * 0.82, height=pdf.width * 0.82 *
                           ((2.9 if len(frame) <= 9 else 4) / 9)), Spacer(1, 15)]
        for label, part in _document_tables(frame):
            if label:
                flow += [PageBreak(), paragraph(f"{name} · {label}", title), paragraph(context), Spacer(1, 12)]
            for group, columns in enumerate(_table_groups(part)):
                if group:
                    flow += [PageBreak(), paragraph(f"{name} · продовження", title), paragraph(context), Spacer(1, 12)]
                rows = [[paragraph(column, head) for column in columns]]
                rows.extend([paragraph(value) for value in row]
                            for row in part[columns].itertuples(index=False, name=None))
                def weight(column):
                    length = part[column].map(lambda v: len(_display(v))).quantile(.9)
                    if column == columns[0] and length <= 12:
                        return .75
                    return max(.9, min(4.8, length / 17))
    
                weights = [weight(column) for column in columns]
                table = LongTable(rows, colWidths=[(pdf.width - 12) * w / sum(weights) for w in weights],
                                  repeatRows=1, splitInRow=0, hAlign="LEFT")
                table.setStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), navy),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6FC")]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D5E0EE")),
                ])
                flow.append(table)

    def footer(canvas, doc):
        canvas.setFont("DejaVuSans", 8)
        canvas.setFillColor(navy)
        canvas.drawString(30, 17, TITLE)
        canvas.drawRightString(doc.pagesize[0] - 30, 17, str(doc.page))

    pdf.build(flow, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()


def build_format(format_name, tables, year, context, *, infographics=None):
    if format_name == "CSV":
        return build_csv(tables, year)
    if format_name == "Excel":
        return build_excel(tables, context, infographics=infographics), f"МіО_{year}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    if format_name == "DOCX":
        return build_docx(tables, context), f"МіО_{year}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    if format_name == "PDF":
        return build_pdf(tables, context), f"МіО_{year}.pdf", "application/pdf"
    raise ValueError(format_name)
