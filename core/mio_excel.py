"""Render annual MіO data in the two infographic layouts used in Google Sheets."""
from copy import copy
from io import BytesIO
from math import cos, pi, sin
from pathlib import Path
from statistics import mean
from textwrap import wrap

import pandas as pd
from openpyxl import load_workbook
from openpyxl.cell.cell import MergedCell
from openpyxl.chart.data_source import NumVal, StrVal
from openpyxl.drawing.image import Image
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.pagebreak import Break

from core.exports import write_styled_excel
from core.mio_infographics import INFOGRAPHICS

TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "mio_infographic_template.xlsx"
EMPTY = "За вибраними параметрами даних немає."


def _value(sheet, address, value, *, percent=False):
    cell = sheet[address]
    if pd.isna(value) or value == "":
        value = "—"
    if percent and not isinstance(value, str):
        value /= 100
        cell.number_format = "0.0%"
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"
    return cell


def _wrap(sheet, address, value):
    cell = _value(sheet, address, value)
    alignment = copy(cell.alignment)
    alignment.wrap_text = True
    cell.alignment = alignment
    return cell


def _layout_band(sheet, first, last):
    cells = [(cell.row - first, cell.column, cell.value, cell._style)
             for row in sheet.iter_rows(min_row=first, max_row=last) for cell in row
             if not isinstance(cell, MergedCell) and (cell.has_style or cell.value is not None)]
    heights = {row - first: sheet.row_dimensions[row].height for row in range(first, last + 1)
               if row in sheet.row_dimensions}
    merges = [(area.min_row - first, area.max_row - first, area.min_col, area.max_col)
              for area in sheet.merged_cells.ranges if first <= area.min_row <= area.max_row <= last]
    return cells, heights, merges


def _place_band(sheet, row, band):
    cells, heights, merges = band
    for offset, column, value, style in cells:
        cell = sheet.cell(row + offset, column)
        cell._style = style
        cell.value = value
        if isinstance(value, str):
            cell.data_type = "s"
    for offset, height in heights.items():
        sheet.row_dimensions[row + offset].height = height
    for top, bottom, left, right in merges:
        sheet.merge_cells(start_row=row + top, end_row=row + bottom, start_column=left, end_column=right)


def _clear_rows(sheet, first):
    for area in list(sheet.merged_cells.ranges):
        if area.min_row >= first:
            sheet.unmerge_cells(str(area))
    sheet.delete_rows(first, sheet.max_row - first + 1)
    for row in list(sheet.row_dimensions):
        if row >= first:
            del sheet.row_dimensions[row]


def _bar(sheet, address, value, color):
    if value is not None and value > 0:
        _value(sheet, address, value, percent=True)
        sheet.conditional_formatting.add(address, DataBarRule(
            start_type="num", start_value=0, end_type="num", end_value=1, color=color, showValue=False,
        ))


def _chart_values(series, values):
    literals = series.val.numLit
    literals.ptCount = len(values)
    literals.pt = [NumVal(idx=index, v=value) for index, value in enumerate(values) if value is not None]


def _finish(sheet, last_row, last_column):
    sheet.sheet_view.showGridLines = False
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_area = f"A1:{last_column}{last_row}"


def _caption(sheet, address, value, end):
    sheet.merge_cells(f"{address}:{end}")
    cell = _value(sheet, address, value)
    cell.font = Font(name="Arial", size=10, color="29496A")
    cell.alignment = Alignment(vertical="center", wrap_text=True)


def _overview(sheet, report, context):
    bands = [_layout_band(sheet, row, row + 1) for row in range(23, 33, 2)]
    _clear_rows(sheet, 23)
    _caption(sheet, "C2", context, "O2")
    for start, end, label in (("L8", "N8", "БЮДЖЕТНИХ\nПРОГРАМ"),
                               ("P8", "R8", "БЮДЖЕТНІ\nКОШТИ")):
        sheet.merge_cells(f"{start}:{end}")
        _wrap(sheet, start, label).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet["S3"].alignment = Alignment(horizontal="center", vertical="center")
    sheet["T3"].alignment = Alignment(horizontal="center", vertical="center")
    available = [goal.integral for goal in report.goals if goal.integral is not None]
    progress = mean(available) if available else None
    for address, value in {
        "T3": report.year, "H4": len(report.goals), "H6": sum(len(goal.tasks) for goal in report.goals),
        "H8": sum(goal.outcomes.planned for goal in report.goals), "L6": report.budget_programs,
        "Q6": ("—" if report.budget_plan_bln is None else
               f"{report.budget_plan_bln * 1000:,.0f}".replace(",", " ") + " млн грн"),
        "U12": f"за {report.year} рік", "B21": f"{report.year} РІК", "U22": f"за {report.year} рік",
    }.items():
        _value(sheet, address, value)
    for address in ("D15", "J15"):
        sheet[address].value = None
    for address in ("F15", "L15", "F16", "L16"):
        sheet[address].value = None
    for start, end, title in (("C16", "F16", "ВИКОНАННЯ СТРАТПЛАНУ"),
                              ("I16", "L16", "ВИКОНАННЯ БЮДЖЕТНИХ ПРОГРАМ")):
        sheet.merge_cells(f"{start}:{end}")
        label = _wrap(sheet, start, title)
        label.font = Font(name="Arial", size=14, bold=True, color="094B65")
        label.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for address in ("D17", "J17"):
        sheet[address].value = None

    radar = sheet._charts[0]
    radar.anchor.ext.cy = int(325 * 9525)
    series = radar.series[0]
    series.tx.v = str(report.year)
    categories = series.cat.strLit
    categories.ptCount = len(report.goals)
    categories.pt = [StrVal(idx=index, v=f"СЦ {goal.code.rstrip('.')}")
                     for index, goal in enumerate(report.goals)]
    _chart_values(series, [None if goal.integral is None else goal.integral / 100 for goal in report.goals])
    radar.display_blanks = "gap"
    _gauge(sheet, "C12", progress, size=(305, 172))
    _gauge(sheet, "I12", report.budget_execution, size=(305, 172))

    row = 23
    for index, goal in enumerate(report.goals):
        _place_band(sheet, row, bands[min(index, len(bands) - 1)])
        outcome = goal.outcomes
        for column, value in {
            "C": f"СЦ {goal.code.rstrip('.')}", "G": len(goal.tasks), "H": outcome.planned,
            "I": f"{outcome.done} з {outcome.planned}", "K": goal.budget_programs,
            "U": f"СЦ {goal.code.rstrip('.')}",
        }.items():
            _value(sheet, f"{column}{row}", value)
        _wrap(sheet, f"D{row}", goal.name)
        sheet.row_dimensions[row].height = max(sheet.row_dimensions[row].height or 28,
                                              len(wrap(goal.name, width=46)) * 14)
        _value(sheet, f"O{row}", goal.integral, percent=True)
        _bar(sheet, f"P{row + 1}", goal.integral, "4DA395")
        _bar(sheet, f"I{row + 1}", 100 * outcome.done / outcome.planned if outcome.planned else None, "356AA9")
        row += 2
    if not report.goals:
        _caption(sheet, "B23", EMPTY, "U23")
        row += 1
    _finish(sheet, row - 1, "U")


def _gauge(sheet, address, value, *, size):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.patches import Wedge

    fig = Figure(figsize=(3.3, 1.75), dpi=120)
    FigureCanvasAgg(fig)
    ax = fig.add_axes([.035, .025, .93, .95], aspect="equal")
    for low, high, color in [(0, .5, "#D97780"), (.5, .8, "#F2CF60"), (.8, 1, "#83BF83")]:
        ax.add_patch(Wedge((0, 0), 1, 180 * (1 - high), 180 * (1 - low), width=.18, color=color))
    if value is not None:
        angle = pi * (1 - max(0, min(100, value)) / 100)
        ax.plot([0, .82 * cos(angle)], [0, .82 * sin(angle)], color="#032A63", linewidth=2)
        ax.scatter([0], [0], color="#032A63", s=12)
    ax.text(0, -.03, "—" if value is None else f"{value:.1f}%".replace(".", ","),
            va="top", ha="center", color="#032A63", fontsize=14, fontweight="bold")
    ax.set(xlim=(-1.06, 1.06), ylim=(-.27, 1.06))
    ax.axis("off")
    image = BytesIO()
    fig.savefig(image, format="png", transparent=True)
    image.seek(0)
    gauge = Image(image)
    gauge.width, gauge.height = size
    sheet.add_image(gauge, address)


def _indicators(sheet, start, columns, indicators, *, wrap_width):
    name, fact, progress, target = columns
    for offset, indicator in enumerate(indicators):
        row = start + offset
        _wrap(sheet, f"{name}{row}", indicator.name)
        sheet.row_dimensions[row].height = max(sheet.row_dimensions[row].height or 16,
                                              len(wrap(indicator.name, width=wrap_width)) * 12)
        _value(sheet, f"{fact}{row}", indicator.fact)
        _value(sheet, f"{progress}{row}", indicator.progress, percent=True)
        _value(sheet, f"{target}{row}", indicator.target)


def _task_cards(sheet, row, tasks, year, task_band, extra_band):
    _place_band(sheet, row, task_band)
    extra = max(0, max(len(task.indicators) for task in tasks) - 4)
    for i in range(extra):
        _place_band(sheet, row + 10 + i, extra_band)
    groups = ("BCDE", "FGHI", "JKLM", "NOPQ")
    for (name, fact, progress, target), task in zip(groups, tasks):
        _value(sheet, f"{name}{row}", f"ЗАВДАННЯ {task.code}")
        _wrap(sheet, f"{name}{row + 1}", task.name)
        sheet.row_dimensions[row + 1].height = max(sheet.row_dimensions[row + 1].height or 16,
                                                   len(wrap(task.name, width=52)) * 13)
        _wrap(sheet, f"{name}{row + 2}", "Прогрес за індикаторами")
        _value(sheet, f"{fact}{row + 2}", task.progress, percent=True)
        _bar(sheet, f"{fact}{row + 3}", task.progress, "4DA395")
        _wrap(sheet, f"{fact}{row + 4}", f"Факт\n{year} рік")
        _wrap(sheet, f"{progress}{row + 4}", "Оцінка прогресу, %")
        _wrap(sheet, f"{target}{row + 4}", "План на 2028 рік")
        _indicators(sheet, row + 6, (name, fact, progress, target), task.indicators, wrap_width=24)
    return row + 10 + extra


def _task_results(sheet, row, task, year, band):
    _place_band(sheet, row, band)
    sheet.merge_cells(f"B{row}:Q{row}")
    _wrap(sheet, f"B{row}", f"СТАН ВИКОНАННЯ ЗАХОДІВ ЗАВДАННЯ {task.code} ЗА {year} РІК")
    _wrap(sheet, f"B{row + 1}", f"{task.code} {task.name}")
    outcome = task.outcomes
    _value(sheet, f"F{row + 2}", outcome.planned)
    _value(sheet, f"K{row + 2}", task.execution, percent=True)
    _bar(sheet, f"M{row + 3}", task.execution, "356AA9")
    for offset, (label, count) in enumerate((
        ("Виконано", outcome.done), ("Частково виконано", outcome.partial),
        ("Не виконано", outcome.not_done), ("Не настав час", outcome.not_yet),
    ), 7):
        sheet.merge_cells(f"F{row + offset}:I{row + offset}")
        _value(sheet, f"F{row + offset}", f"{label} {count} з {outcome.planned}")
    for offset, (label, count) in enumerate((
        ("≥90%", outcome.high), ("50–<90%", outcome.medium),
        ("<50%", outcome.low), ("Без оцінки", outcome.unscored),
    ), 7):
        _wrap(sheet, f"L{row + offset}", label)
        _value(sheet, f"M{row + offset}", count)
    return row + 13


def _detail(sheet, report, context):
    header = _layout_band(sheet, 1, 20)
    goal_indicator = _layout_band(sheet, 17, 17)
    task_cards = _layout_band(sheet, 21, 30)
    task_indicator = _layout_band(sheet, 30, 30)
    task_outcomes = _layout_band(sheet, 42, 54)
    _clear_rows(sheet, 1)

    row = 1
    for goal in report.goals:
        if row > 1:
            sheet.row_breaks.append(Break(id=row - 1))
        _place_band(sheet, row, header)
        _caption(sheet, f"B{row + 1}", context, f"Q{row + 1}")
        _wrap(sheet, f"D{row + 3}", f"Стратегічна ціль {goal.code.rstrip('.')}")
        _wrap(sheet, f"I{row + 3}", goal.name)
        year_cell = _value(sheet, f"P{row + 3}", report.year)
        year_cell.font = Font(name="Arial", size=16, bold=True, color="094B65")
        year_cell.alignment = Alignment(horizontal="center", vertical="center")
        sheet.row_dimensions[row + 3].height = max(27, len(wrap(goal.name, width=55)) * 10)
        for column, value in {"D": goal.outcomes.planned, "F": goal.departments, "I": goal.documents}.items():
            _value(sheet, f"{column}{row + 7}", value)
        _value(sheet, f"L{row + 7}", goal.execution, percent=True)
        _value(sheet, f"L{row + 10}", goal.progress, percent=True)
        _bar(sheet, f"M{row + 8}", goal.execution, "356AA9")
        _bar(sheet, f"M{row + 11}", goal.progress, "4DA395")
        _value(sheet, f"H{row + 12}", f"Факт за {report.year} рік")
        _gauge(sheet, f"M{row + 13}", goal.integral, size=(216, 115))
        gauge_label = _wrap(sheet, f"P{row + 13}", "ІНТЕГРАЛЬНА\nОЦІНКА")
        gauge_label.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for offset in (17, 18):
            sheet.merge_cells(f"B{row + offset}:G{row + offset}")
        extra = max(0, len(goal.indicators) - 6)
        for i in range(extra):
            _place_band(sheet, row + 20 + i, goal_indicator)
        _indicators(sheet, row + 13, ("B", "H", "J", "K"), goal.indicators[:6], wrap_width=82)
        _indicators(sheet, row + 20, ("B", "H", "J", "K"), goal.indicators[6:], wrap_width=82)
        row += 20 + extra

        for index in range(0, len(goal.tasks), 4):
            row = _task_cards(sheet, row, goal.tasks[index:index + 4], report.year, task_cards, task_indicator)
        for task in goal.tasks:
            if task.outcomes.planned:
                row = _task_results(sheet, row, task, report.year, task_outcomes)
    if not report.goals:
        _place_band(sheet, 1, _layout_title(header))
        _caption(sheet, "B2", context, "Q2")
        _caption(sheet, "B4", EMPTY, "Q4")
        row = 5
    _finish(sheet, row - 1, "R")


def _layout_title(band):
    cells, _, merges = band
    return [cell for cell in cells if cell[0] == 0], {0: 80}, [area for area in merges if area[1] == 0]


def _append_tables(workbook, tables, context):
    if not tables:
        return
    rendered = load_workbook(BytesIO(write_styled_excel(tables, freeze_first_col=1, report_context=context)))
    for source in rendered:
        target = workbook.create_sheet(source.title)
        target.sheet_view.showGridLines = False
        target.freeze_panes = source.freeze_panes
        target.auto_filter.ref = source.auto_filter.ref
        target.oddHeader.left = copy(source.oddHeader.left)
        for key, dimension in source.column_dimensions.items():
            target.column_dimensions[key] = copy(dimension)
        for key, dimension in source.row_dimensions.items():
            target.row_dimensions[key] = copy(dimension)
        for row in source.iter_rows():
            for cell in row:
                result = target.cell(cell.row, cell.column, cell.value)
                if cell.data_type == "f":
                    result.data_type = "s"
                result.font, result.fill, result.border, result.alignment = (
                    copy(cell.font), copy(cell.fill), copy(cell.border), copy(cell.alignment)
                )
                result.number_format = cell.number_format
        _finish(target, target.max_row, get_column_letter(target.max_column))
        target.print_title_rows = "1:1"


def build_infographic_workbook(tables, report, context):
    workbook = load_workbook(TEMPLATE, rich_text=True)
    for sheet, title, render in zip(tuple(workbook.worksheets), INFOGRAPHICS, (_overview, _detail)):
        if title in tables:
            sheet.title = title
            render(sheet, report, context)
        else:
            workbook.remove(sheet)
    _append_tables(workbook, {name.replace("/", " і "): frame
                             for name, frame in tables.items() if name not in INFOGRAPHICS}, context)
    workbook.active = 0
    workbook.properties.title = "Оцінка стратегічних результатів"
    output = BytesIO()
    workbook.save(output)
    return output.getvalue()
