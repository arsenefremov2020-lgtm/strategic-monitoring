"""Regression checks for annual MіO downloads and infographic scope."""
from io import BytesIO
from zipfile import ZipFile

import pandas as pd
from openpyxl import load_workbook

from core import mio_export, mio_shared
from core.mio_infographics import INFOGRAPHICS, build_infographics, infographic_frame
from test_mio_updated import plan, request


def test_infographic_export_includes_every_goal_and_only_selected_sheets():
    first = plan()
    second = first.copy()
    for column in ("code", "parent_goal_code", "parent_task_code"):
        second[column] = second[column].str.replace(r"^5\.", "8.", regex=True)
    second.loc[second["object_type"].eq("goal"), "name"] = "Друга ціль"
    source = pd.concat([first, second], ignore_index=True)
    facts = pd.DataFrame([
        request("5.6.9.", 75), request("5.", "так", indicator="Показник цілі"),
        request("5.6.", "ні", indicator="Показник завдання"), request("8.6.9.", 100),
        request("8.6.9.", 28, year=2029),
    ])
    year = 2026
    measures = mio_shared.build_rv_measures_table(source, facts, year)
    hierarchy = mio_shared.build_rv_goals_table(source, facts, year, measure_results=measures)
    indicators = mio_shared.build_mio_goals_tasks_table(source, facts)
    detail, integral = mio_shared.build_integral_table(
        source, facts, years=[year], indicators=indicators, hierarchy_results={year: hierarchy},
    )
    report = build_infographics(source, measures, hierarchy, indicators, detail, integral, pd.DataFrame(), year)
    assert [(goal.code, goal.outcomes.planned, goal.integral) for goal in report.goals] == [
        ("5.", 1, 65), ("8.", 1, None),
    ]
    assert [goal.tasks[0].code for goal in report.goals] == ["5.6.", "8.6."]
    tables = {title: infographic_frame(report, goals=i == 0) for i, title in enumerate(INFOGRAPHICS)}
    book = load_workbook(BytesIO(mio_export.build_excel(tables, "2026 рік", infographics=report)))
    assert book.sheetnames == list(INFOGRAPHICS)
    overview, detail = book.worksheets
    assert (overview["H4"].value, overview["H6"].value, overview["H8"].value) == (2, 2, 2)
    assert overview["O23"].value == .65
    assert overview["O25"].value == "—"
    radar = overview._charts[0].series[0]
    assert [point.v for point in radar.cat.strLit.pt] == ["СЦ 5", "СЦ 8"]
    assert [(point.idx, point.v) for point in radar.val.numLit.pt] == [(0, .65)]
    assert [overview.max_column, detail.max_column] == [21, 18]
    assert overview.sheet_state == detail.sheet_state == "visible"
    assert [cell.value for row in detail for cell in row if str(cell.value).startswith("ЗАВДАННЯ ")] == [
        "ЗАВДАННЯ 5.6.", "ЗАВДАННЯ 8.6.",
    ]
    assert detail["C23"].value == 0
    assert all(cell.data_type != "f" for sheet in book for row in sheet for cell in row)

    only_tasks = {INFOGRAPHICS[1]: tables[INFOGRAPHICS[1]]}
    workbook = load_workbook(BytesIO(mio_export.build_excel(only_tasks, "2026 рік", infographics=report)))
    assert workbook.sheetnames == [INFOGRAPHICS[1]]
    csv, _, mime = mio_export.build_csv(only_tasks, year)
    assert mime == "text/csv"
    assert "5.6." in csv.decode("utf-8-sig") and "8.6." in csv.decode("utf-8-sig")
    csv_zip, _, mime = mio_export.build_csv(tables, year)
    assert mime == "application/zip"
    assert sorted(ZipFile(BytesIO(csv_zip)).namelist()) == sorted(f"{title}_{year}.csv" for title in INFOGRAPHICS)


def test_empty_infographic_export_keeps_selected_sheet():
    empty = pd.DataFrame()
    report = build_infographics(plan().iloc[0:0], empty, empty, empty, empty, empty, empty, 2029)
    tables = {title: infographic_frame(report, goals=i == 0) for i, title in enumerate(INFOGRAPHICS)}
    workbook = load_workbook(BytesIO(mio_export.build_excel(tables, "2029 рік", infographics=report)))
    assert workbook.sheetnames == list(INFOGRAPHICS)
    assert workbook.worksheets[0]["H4"].value == 0
    assert "даних немає" in workbook.worksheets[1]["B4"].value
