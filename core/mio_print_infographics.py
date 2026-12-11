"""Print the same styled infographic ranges that the Excel export uses."""
from functools import lru_cache
from io import BytesIO
from itertools import accumulate
from pathlib import Path
import math

from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.styles.colors import COLOR_INDEX
from openpyxl.utils.cell import coordinate_to_tuple
from PIL import Image, ImageDraw, ImageFont

from core.mio_excel import TEMPLATE, _detail, _overview
from core.mio_infographics import INFOGRAPHICS

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"
INK = "#0D4B62"


@lru_cache(maxsize=128)
def _font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


def _color(color, fallback):
    if color is None:
        return fallback
    if color.type == "rgb":
        return f"#{color.rgb[-6:]}"
    if color.type == "indexed" and 0 <= color.indexed < len(COLOR_INDEX):
        return f"#{COLOR_INDEX[color.indexed][-6:]}"
    if color.type == "theme":
        return {0: "#FFFFFF", 1: "#000000", 2: "#EDF3F5", 3: INK}.get(color.theme, fallback)
    return fallback


def _value(cell):
    value = cell.value
    if value is None:
        return ""
    if isinstance(value, (int, float)) and "%" in cell.number_format:
        return f"{value * 100:.1f}%".replace(".", ",")
    return str(value)


def _wrap(draw, value, font, width):
    lines = []
    for paragraph in value.split("\n"):
        current = ""
        for word in paragraph.split():
            line = f"{current} {word}".strip()
            if current and draw.textlength(line, font=font) > width:
                lines.append(current)
                current = word
            else:
                current = line
        lines.append(current)
    return lines


def _paint_text(image, area, cell):
    value = _value(cell).strip().replace("🚩", "").replace("🎯", "")
    if not value:
        return
    x0, y0, x1, y1 = area
    width, height = x1 - x0, y1 - y0
    if width <= 4 or height <= 4:
        return
    rotation = cell.alignment.textRotation in (90, 180, 255)
    if rotation:
        width, height = height, width
    tile = Image.new("RGBA", (width, height))
    draw = ImageDraw.Draw(tile)
    size = round((cell.font.sz or 10) * 1.33)
    while True:
        font = _font(size, bool(cell.font.bold))
        lines = _wrap(draw, value, font, max(4, width - 8))
        line_height = size + 3
        if ((line_height * len(lines) <= height - 3
             and all(draw.textlength(line, font=font) <= width - 5 for line in lines)) or size <= 6):
            break
        size -= 1
    y = 2 if cell.alignment.vertical == "top" else max(0, (height - len(lines) * line_height) // 2)
    color = _color(cell.font.color, INK)
    if color.upper() == "#FFFFFF" and cell.fill.patternType is None:
        color = INK
    for line in lines:
        length = draw.textlength(line, font=font)
        alignment = cell.alignment.horizontal
        x = (width - length) / 2 if alignment == "center" else width - length - 4 if alignment == "right" else 4
        draw.text((max(2, x), y), line, font=font, fill=color, anchor="lt")
        y += line_height
    if rotation:
        tile = tile.rotate(90, expand=True)
    image.paste(tile, (x0, y0), tile)


def _radar(size, goals):
    width, height = size
    image = Image.new("RGBA", size)
    draw = ImageDraw.Draw(image)
    count = len(goals)
    if not count:
        return image
    x, y, radius = int(width * .47), int(height * .50), min(width, height) * .36

    def at(index, fraction):
        angle = math.tau * index / count - math.pi / 2
        return x + math.cos(angle) * radius * fraction, y + math.sin(angle) * radius * fraction

    for fraction in (.25, .5, .75, 1):
        vertices = [at(i, fraction) for i in range(count)]
        if count >= 3:
            draw.polygon(vertices, outline="#B6CCD1", width=1)
        else:
            r = radius * fraction
            draw.ellipse((x - r, y - r, x + r, y + r), outline="#B6CCD1", width=1)
    for i, goal in enumerate(goals):
        draw.line(((x, y), at(i, 1)), fill="#B6CCD1", width=1)
        draw.text(at(i, 1.18), f"СЦ {goal.code.rstrip('.')}", fill=INK, font=_font(14, True), anchor="mm")
    for i, goal in enumerate(goals):
        if goal.integral is None:
            continue
        xx, yy = at(i, min(1, max(0, goal.integral / 100)))
        following = goals[(i + 1) % count].integral
        if following is not None and count > 1:
            draw.line(((xx, yy), at((i + 1) % count, min(1, following / 100))), fill="#287E88", width=4)
        draw.ellipse((xx - 4, yy - 4, xx + 4, yy + 4), fill="#287E88")
    return image


def _images(sheet, xpos, ypos):
    visuals = []
    for obj in sheet._images:
        a = obj.anchor
        if isinstance(a, str):
            row, column = coordinate_to_tuple(a)
            x, y = xpos[column - 1], ypos[row - 1]
            size = (int(obj.width), int(obj.height))
        else:
            marker = a._from
            x = xpos[marker.col] + round(marker.colOff / 9525)
            y = ypos[marker.row] + round(marker.rowOff / 9525)
            size = (round(a.ext.cx / 9525), round(a.ext.cy / 9525))
        with Image.open(BytesIO(obj._data())) as graphic:
            visuals.append((x, y, graphic.convert("RGBA").resize(size, Image.Resampling.LANCZOS)))
    return visuals


def _column_widths(sheet):
    dimensions = list(sheet.column_dimensions.values())
    for index in range(1, sheet.max_column + 1):
        width = next((d.width for d in dimensions if (d.min or 0) <= index <= (d.max or 0)), None)
        yield max(27, round((width or 8.43) * 7 + 5))


def _page_ranges(sheet, ypos, width):
    if not sheet.row_breaks.brk:
        goal_starts = [1]
    else:
        goal_starts = [1, *(b.id + 1 for b in sheet.row_breaks.brk)]
    goal_starts.append(sheet.max_row + 1)
    limit = round(width * .69)
    for first, end in zip(goal_starts, goal_starts[1:]):
        starts = [first]
        for row in range(first + 1, end):
            labels = (str(sheet[f"{letter}{row}"].value or "") for letter in "BFJN")
            if any(label.startswith(("ЗАВДАННЯ ", "СТАН ВИКОНАННЯ ЗАХОДІВ ЗАВДАННЯ")) for label in labels):
                starts.append(row)
        starts.append(end)
        current = first
        for start, stop in zip(starts, starts[1:]):
            if start > current and ypos[stop - 1] - ypos[current - 1] > limit:
                yield first, current, start
                current = start
        yield first, current, end


def infographic_pages(name, report, context):
    """Yield PNG bytes and dimensions for full-width, vertically paginated sections."""
    workbook = load_workbook(TEMPLATE, rich_text=True)
    sheet = workbook.worksheets[INFOGRAPHICS.index(name)]
    (_overview if name == INFOGRAPHICS[0] else _detail)(sheet, report, context)
    xpos = list(accumulate(_column_widths(sheet), initial=0))
    ypos = list(accumulate(
        (round((sheet.row_dimensions[r].height or sheet.sheet_format.defaultRowHeight or 15) * 4 / 3)
         for r in range(1, sheet.max_row + 1)), initial=0,
    ))
    visuals = _images(sheet, xpos, ypos)
    if sheet._charts:
        anchor = sheet._charts[0].anchor
        position = anchor._from
        graphics = _radar((round(anchor.ext.cx / 9525), round(anchor.ext.cy / 9525)), report.goals)
        visuals.append((xpos[position.col] + round(position.colOff / 9525),
                        ypos[position.row] + round(position.rowOff / 9525), graphics))
        bands = [(1, 1, sheet.max_row + 1)]
    else:
        bands = list(_page_ranges(sheet, ypos, xpos[-1]))
    merged = {(r.min_row, r.min_col): (r.max_row, r.max_col) for r in sheet.merged_cells.ranges}
    data_bars = {str(key.sqref): rules[0].dataBar.color.rgb[-6:]
                 for key, rules in sheet.conditional_formatting._cf_rules.items()
                 if rules and rules[0].dataBar is not None}
    for goal_start, first, stop in bands:
        top, bottom = ypos[first - 1], ypos[stop - 1]
        banner = 35 if first > goal_start else 0
        page = Image.new("RGB", (xpos[-1], bottom - top + banner), "white")
        draw = ImageDraw.Draw(page)
        if banner:
            draw.rectangle((0, 0, xpos[-1], banner), fill=INK)
            goal = sheet[f"D{goal_start + 3}"].value
            year = sheet[f"P{goal_start + 3}"].value
            draw.text((25, banner / 2), f"{goal}  ·  {year} рік", fill="#FFCC52", font=_font(17, True), anchor="lm")
        text_cells = []
        for row in sheet.iter_rows(min_row=first, max_row=stop - 1):
            for cell in row:
                if isinstance(cell, MergedCell):
                    continue
                end_r, end_c = merged.get((cell.row, cell.column), (cell.row, cell.column))
                rect = (xpos[cell.column - 1], ypos[cell.row - 1] - top + banner,
                        xpos[end_c], ypos[min(end_r, stop - 1)] - top + banner)
                if cell.fill.patternType == "solid":
                    draw.rectangle(rect, fill=_color(cell.fill.fgColor, "#FFFFFF"))
                if cell.coordinate in data_bars:
                    x0, y0, x1, y1 = rect
                    span = round((x1 - x0) * max(0, min(1, cell.value)))
                    draw.rounded_rectangle((x0, y0 + 2, x0 + span, y1 - 2), radius=3,
                                           fill=f"#{data_bars[cell.coordinate]}")
                elif cell.value is not None:
                    text_cells.append((rect, cell))
        for rect, cell in text_cells:
            _paint_text(page, rect, cell)
        for x, y, visual in visuals:
            if top <= y < bottom:
                page.paste(visual, (x, y - top + banner), visual)
        buffer = BytesIO()
        page.save(buffer, format="PNG")
        yield buffer.getvalue(), page.size
