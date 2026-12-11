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


def test_calculation_headers_match_google_sheet_and_stay_on_one_table_in_word():
    from docx import Document
    from docx.oxml.ns import qn

    source = {
        "М_заходи": (16, "Співвідношення Факту і Плану, %", "Стан виконання"),
        "РВ (Заходи)": (10, "Кінцевий результат", "рік"),
        "РВ (СЦ, Завдання)": (8, "Стратегічні ЦІЛІ / Завдання / Заходи", "Кінцевий результат"),
        "МіО цілі/завдання": (15, "Відхилення Факту і цільового орієнтиру", "Цільові орієнтири на кінець 2028 року"),
        "Інт_Оцінка": (11, "ІНТЕГРАЛЬНА ОЦІНКА", "Зведена оцінка виконання завдань по індикаторам"),
        "МіО Фінансування": (14, "Державний бюджет України", "МТД та інші джерела фінансування"),
    }
    year = 2028
    tables = {name: pd.DataFrame() for name in source}
    excel, _, _ = mio_export.build_format("Excel", tables, year, "2028 рік")
    word, _, _ = mio_export.build_format("DOCX", tables, year, "2028 рік")
    pdf, _, _ = mio_export.build_format("PDF", tables, year, "2028 рік")
    book = load_workbook(BytesIO(excel))
    doc = Document(BytesIO(word))
    assert len(book.worksheets) == len(doc.tables) == 6
    assert pdf.startswith(b"%PDF-")
    for sheet, table, (column_count, *labels) in zip(book, doc.tables, source.values()):
        assert sheet.max_column == len(table.columns) == column_count
        assert any("2028" == c.value for row in sheet for c in row)
        for label in labels:
            assert any(c.value == label for row in sheet for c in row)
            assert any(c.text == label for row in table.rows for c in row.cells)
        assert table.rows[0]._tr.trPr.find(qn("w:tblHeader")) is not None
    assert "G1:N1" in book["М_заходи"].merged_cells
    assert "G2:H2" in book["М_заходи"].merged_cells


def test_integrated_sheet_keeps_indicator_and_component_values():
    year = 2026
    frame = pd.DataFrame([{
        "Рівень": "goal", "Код": "1.", "Власник": "Назва цілі", "Індикатор": "Показник",
        "Од. виміру": "од.", f"fact_{year}": 4, f"h_{year}": 0, f"i_{year}": 75,
        f"j_{year}": 100, f"k_{year}": 40, f"int_{year}": 65,
    }])
    raw, _, _ = mio_export.build_format("Excel", {"Інт_Оцінка": frame}, year, "2026 рік")
    sheet = load_workbook(BytesIO(raw)).active
    assert [cell.value for cell in sheet[4]] == [
        "СЦ 1", "1.", "Назва цілі", "Показник", "од.", 4, 0, .75, 1, .4, .65,
    ]
