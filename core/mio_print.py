"""Word and PDF reports with full-width, vertically paginated source tables."""
from html import escape
from io import BytesIO
from pathlib import Path

from core.mio_export_tables import SYMBOLS, annual_table, display
from core.mio_infographics import INFOGRAPHICS

TITLE = "Оцінка стратегічних результатів"
EMPTY = "За вибраними параметрами даних немає."
NAVY = "0D4B62"
PALE = "DDECEF"
LINE = "CEDDE2"


def _contents(tables, year, context, infographics):
    for name, frame in tables.items():
        if name in INFOGRAPHICS:
            from core.mio_print_infographics import infographic_pages

            if infographics is None:
                raise ValueError("Infographic data is required for the selected sheets.")
            yield name, None, infographic_pages(name, infographics, context)
        else:
            yield name, annual_table(name, frame, year), ()


def _widths(data, available):
    total = sum(column.width for column in data.columns)
    return [available * column.width / total for column in data.columns]


def _scaled_image(dimensions, available_width, available_height):
    width, height = dimensions
    scale = min(available_width / width, available_height / height)
    return width * scale, height * scale


def build_docx(tables, context, year, infographics):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    doc = Document()
    doc.core_properties.title = TITLE
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Cm(42), Cm(29.7)
    section.left_margin = section.right_margin = Cm(1.4)
    section.top_margin = Cm(1.45)
    section.bottom_margin = Cm(1.4)
    section.header_distance = section.footer_distance = Cm(.65)
    page_width = (section.page_width - section.left_margin - section.right_margin) / 12700
    page_height = (section.page_height - section.top_margin - section.bottom_margin) / 12700
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Arial", Pt(9)
    normal.font.color.rgb = RGBColor.from_string("183542")
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.04
    title = doc.styles["Heading 1"]
    title.font.name, title.font.size = "Arial", Pt(17)
    title.font.color.rgb = RGBColor.from_string(NAVY)
    title.paragraph_format.space_before = Pt(0)
    title.paragraph_format.space_after = Pt(9)
    header = section.header.paragraphs[0]
    header.add_run(context).font.size = Pt(9)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    footer._p.append(field)

    def populate(cell, value, *, width=None, color=None, fill=None, bold=False, centered=False):
        if width is not None:
            cell.width = Pt(width)
        cell.vertical_alignment = (WD_CELL_VERTICAL_ALIGNMENT.CENTER if bold else WD_CELL_VERTICAL_ALIGNMENT.TOP)
        paragraph = cell.paragraphs[0]
        if centered:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if fill:
            shading = OxmlElement("w:shd")
            shading.set(qn("w:fill"), fill)
            cell._tc.get_or_add_tcPr().append(shading)
        run = paragraph.add_run(value)
        if bold:
            run.bold = True
        if color:
            run.font.color.rgb = RGBColor.from_string(color)

    for index, (name, data, images) in enumerate(_contents(tables, year, context, infographics)):
        if index:
            heading = doc.add_heading(name, 1) if data is not None else None
            if heading is not None:
                heading.paragraph_format.page_break_before = True
            else:
                doc.add_page_break()
        elif data is not None:
            doc.add_heading(name, 1)
        if data is None:
            for image_index, (graphic, pixels) in enumerate(images):
                if image_index:
                    doc.add_page_break()
                width, height = _scaled_image(pixels, page_width, page_height - 27)
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.add_run().add_picture(BytesIO(graphic), width=Pt(width), height=Pt(height))
            continue

        widths = _widths(data, page_width)
        table = doc.add_table(rows=data.header_count, cols=len(data.columns))
        table.autofit = False
        table.style = "Table Grid"
        props = table._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            line = OxmlElement(f"w:{edge}")
            for key, value in {"val": "single", "sz": "4", "color": LINE}.items():
                line.set(qn(f"w:{key}"), value)
            borders.append(line)
        props.append(borders)
        margins = OxmlElement("w:tblCellMar")
        for edge, size in {"top": 48, "bottom": 48, "left": 67, "right": 67}.items():
            margin = OxmlElement(f"w:{edge}")
            margin.set(qn("w:w"), str(size))
            margin.set(qn("w:type"), "dxa")
            margins.append(margin)
        props.append(margins)
        for column, width in zip(table.columns, widths):
            column.width = Pt(width)
        for row in table.rows:
            for cell, width in zip(row.cells, widths):
                cell.width = Pt(width)
            row._tr.get_or_add_trPr().append(OxmlElement("w:tblHeader"))
        for top, bottom, left, right, label in data.header_cells():
            cell = table.cell(top, left)
            if top != bottom or left != right:
                cell = cell.merge(table.cell(bottom, right))
            populate(cell, label, color="FFFFFF" if not top else NAVY,
                     fill=NAVY if not top else PALE, bold=True, centered=True)

        for ri, record in enumerate(data.rows):
            row = table.add_row()
            row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
            for cell, column, value, width in zip(row.cells, data.columns, record, widths):
                content = display(value, column.unit)
                marker = SYMBOLS.get(content)
                populate(cell, "●" if marker else content, width=width,
                         color=marker.lstrip("#") if marker else None,
                         fill="F0F6F7" if ri % 2 == 0 else None, centered=column.width < 90)
        if not data.rows:
            doc.add_paragraph(EMPTY)

    output = BytesIO()
    doc.save(output)
    return output.getvalue()


def build_pdf(tables, context, year, infographics):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A3, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import Image, LongTable, PageBreak, Paragraph, SimpleDocTemplate

    fonts = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    for font in ("DejaVuSans", "DejaVuSans-Bold"):
        if font not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(font, str(fonts / f"{font}.ttf")))
    output = BytesIO()
    pdf = SimpleDocTemplate(output, pagesize=landscape(A3), title=TITLE,
                            leftMargin=34, rightMargin=34, topMargin=39, bottomMargin=35)
    body_style = ParagraphStyle("Mio body", fontName="DejaVuSans", fontSize=9, leading=11,
                                textColor=colors.HexColor("#183542"))
    centered = ParagraphStyle("Mio centered", parent=body_style, alignment=1)
    heading = ParagraphStyle("Mio title", parent=body_style, fontName="DejaVuSans-Bold",
                             fontSize=17, leading=20, textColor=colors.HexColor("#" + NAVY),
                             spaceAfter=10, keepWithNext=True)
    white_head = ParagraphStyle("Mio head", parent=centered, fontName="DejaVuSans-Bold", fontSize=8.5,
                                textColor=colors.white)
    light_head = ParagraphStyle("Mio light head", parent=white_head, textColor=colors.HexColor("#" + NAVY))

    def paragraph(value, style):
        return Paragraph(escape(value).replace("\n", "<br/>"), style)

    flow = []
    for name, data, images in _contents(tables, year, context, infographics):
        if flow:
            flow.append(PageBreak())
        if data is None:
            for index, (graphic, dimensions) in enumerate(images):
                if index:
                    flow.append(PageBreak())
                width, height = _scaled_image(dimensions, pdf.width - 12, pdf.height - 20)
                flow.append(Image(BytesIO(graphic), width=width, height=height))
            continue

        flow.append(paragraph(name, heading))
        rows = [[""] * len(data.columns) for _ in range(data.header_count)]
        commands = [
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("GRID", (0, 0), (-1, -1), .35, colors.HexColor("#" + LINE)),
            ("ROWBACKGROUNDS", (0, data.header_count), (-1, -1),
             [colors.HexColor("#F0F6F7"), colors.white]),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ]
        for top, bottom, left, right, label in data.header_cells():
            rows[top][left] = paragraph(label, white_head if not top else light_head)
            commands += [
                ("SPAN", (left, top), (right, bottom)),
                ("BACKGROUND", (left, top), (right, bottom), colors.HexColor("#" + (NAVY if not top else PALE))),
                ("VALIGN", (left, top), (right, bottom), "MIDDLE"),
            ]
        for record in data.rows:
            row = []
            for value, column in zip(record, data.columns):
                content = display(value, column.unit)
                marker = SYMBOLS.get(content)
                if marker:
                    row.append(Paragraph(f'<font color="{marker}">●</font>', centered))
                else:
                    row.append(paragraph(content, body_style if column.width >= 90 else centered))
            rows.append(row)
        widths = _widths(data, pdf.width - 12)
        oversized = any(cell.wrap(width - 8, pdf.height)[1] > pdf.height - 100
                        for row in rows[data.header_count:] for cell, width in zip(row, widths))
        table = LongTable(rows, colWidths=widths, repeatRows=data.header_count,
                          splitInRow=int(oversized), hAlign="LEFT")
        table.setStyle(commands)
        flow.append(table)
        if not data.rows:
            flow.append(paragraph(EMPTY, body_style))

    def decorate(canvas, doc):
        canvas.setFont("DejaVuSans", 9)
        canvas.setFillColor(colors.HexColor("#" + NAVY))
        canvas.drawString(34, doc.pagesize[1] - 24, context)
        canvas.drawRightString(doc.pagesize[0] - 34, 19, str(doc.page))

    pdf.build(flow, onFirstPage=decorate, onLaterPages=decorate)
    return output.getvalue()
