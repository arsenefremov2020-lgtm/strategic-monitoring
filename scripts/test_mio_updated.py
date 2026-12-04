"""Regression cases for the 2026–2029 MіO methodology."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from core import mio_shared as mio


def request(code, value, *, year=2026, quarter=4, status="Виконано", indicator=None):
    return {
        "strat_code": code,
        "year": year,
        "quarter": quarter,
        "approval_status": "Погоджено",
        "object_kind": "indicator" if indicator is not None else "measure",
        "indicator_name": indicator,
        "status": status,
        "numeric_value": value if isinstance(value, (int, float)) else None,
        "value_text": value if isinstance(value, str) else None,
    }


def plan():
    return pd.DataFrame([
        {"object_type": "goal", "code": "5.", "name": "Ціль", "indicator": "Показник цілі",
         "parent_goal_code": "5.", "unit": "так/ні", "target_2028_end": "так"},
        {"object_type": "task", "code": "5.6.", "name": "Завдання", "indicator": "Показник завдання",
         "parent_task_code": "5.6.", "unit": "так/ні", "target_2028_end": "так"},
        {"object_type": "measure", "code": "5.6.9.", "name": "Захід", "indicator": "Обсяг",
         "unit": "од.", "target_2026": 100, "target_2029": 100,
         "measure_start_date": "1 квартал 2026 року", "measure_end_date": "4 квартал 2029 року",
         "fin_plan_2026": 10, "fin_plan_2029": 20, "kpkvk": "1201010"},
    ])


class MioUpdatedTests(unittest.TestCase):
    def test_annual_plan_status_boundaries_and_text_fact(self):
        frame = plan()
        values = pd.DataFrame([request("5.6.9.", "75"), request("5.6.9.", 900, quarter=3)])
        monitored = mio.build_mio_measures_table(frame, values, 2026).iloc[0]
        self.assertEqual(monitored["Факт/План, %"], 75)
        self.assertEqual(monitored["Стан · РІК"], mio.ST_PARTIAL)
        result = mio.build_rv_measures_table(frame, values, 2026).iloc[0]
        self.assertEqual(result["Кінцевий результат"], mio.ST_PARTIAL)
        quarter = mio.build_rv_goals_table(frame, values, 2026).set_index("Код")
        self.assertEqual(quarter.loc["5.6.", "Бал · 9 міс"], 1)
        self.assertEqual(mio.mio_fact_plan_ratio("од.", "", "", "", 125, 100), 100)
        self.assertEqual(mio.mio_fact_plan_ratio("од.", "", "", "", "н.д.", 100), "Помилка: факт")
        self.assertEqual(mio.mio_fact_plan_ratio("од.", "", "", "", 50, 0), "Помилка: план ≤ 0")
        self.assertEqual(mio.mio_fact_plan_ratio("так/ні", "", "", "", "ні", "так"), 0)
        self.assertEqual(mio.mio_fact_plan_ratio("од.", mio.ST_OBSOLETE, "", "", 50, 100), "в/а")

    def test_term_view_uses_the_report_period_and_actual_completion_period(self):
        self.assertEqual(mio.period_profile("1 кв. 2026", "2 кв. 2026", "01.08.2026", 2026, "IV"),
                         (mio.ST_DONE, "Із затримкою"))
        self.assertEqual(mio.period_profile("1 кв. 2026", "2 кв. 2026", "01.08.2026", 2026, "I"),
                         ("Виконується", "Без затримки"))

    def test_missing_component_is_unknown_but_zero_participates(self):
        rows = [request("5.6.9.", 75), request("5.", "так", indicator="Показник цілі")]
        _, goals = mio.build_integral_table(plan(), pd.DataFrame(rows), years=(2026,))
        self.assertEqual(goals.iloc[0]["Інтеграл 2026"], "х")
        rows.append(request("5.6.", "ні", indicator="Показник завдання"))
        _, goals = mio.build_integral_table(plan(), pd.DataFrame(rows), years=(2026,))
        self.assertEqual(goals.iloc[0]["Завдання 2026"], 0)
        self.assertEqual(goals.iloc[0]["Інтеграл 2026"], 65)

    def test_no_number_distinguishes_future_from_missing(self):
        frame = plan()
        frame.loc[frame["code"].eq("5.6.9."), "measure_start_date"] = "IV квартал 2029"
        hierarchy = mio.build_rv_goals_table(frame, pd.DataFrame(), 2026).set_index("Код")
        self.assertEqual(hierarchy.loc["5.6.", "Кінцевий результат"], mio.ST_NOTYET)
        hierarchy = mio.build_rv_goals_table(plan(), pd.DataFrame(), 2026).set_index("Код")
        self.assertEqual(hierarchy.loc["5.6.", "Кінцевий результат"], "Немає оцінки")

    def test_2029_finance_uses_2029_physical_score_and_distinguishes_zero(self):
        rows = pd.DataFrame([request("5.6.9.", 50), request("5.6.9.", 80, year=2029)])
        finance = {("5.6.9.", "2029"): {"fact_bln": 16}}
        result = mio.build_financing_table(plan(), rows, finance, 2029)
        self.assertEqual(result.iloc[0]["Стан виконання заходу, %"], 80)
        self.assertEqual(result.iloc[0]["Коефіцієнт еластичності"], 1)
        self.assertEqual(mio.summarize_financing(result), (20, 16, 80))

        zero = mio.build_financing_table(plan(), rows, {("5.6.9.", "2029"): {"fact_bln": 0}}, 2029)
        self.assertEqual(mio.summarize_financing(zero), (20, 0, 0))
        missing = mio.build_financing_table(plan(), rows, {("5.6.9.", ""): {"fact_bln": 4}}, 2029)
        self.assertEqual(mio.summarize_financing(missing), (20, None, None))

    def test_new_financing_sheet_reads_2029_from_its_own_columns(self):
        rows = [[None] * 28 for _ in range(5)]
        for year, index in zip(range(2026, 2030), (5, 11, 17, 23)):
            rows[1][index] = year
            rows[2][index+1] = "факт (млрд грн)"
        rows[4][2] = "5.6.9."
        rows[4][4] = "1201010"
        rows[4][23:25] = [20, 16]
        with tempfile.TemporaryDirectory() as temp:
            workbook = Path(temp) / "Фінансування.xlsx"
            pd.DataFrame(rows).to_excel(workbook, sheet_name="МіО Фінансування (Новий)", index=False, header=False)
            index = mio.load_financing_index(workbook)
        self.assertEqual(index[("5.6.9.", "2029")]["fact_bln"], 16)
        self.assertIsNone(index[("5.6.9.", "2028")]["fact_bln"])

    def test_unnamed_indicator_fact_only_used_when_code_is_unambiguous(self):
        frame = plan()
        other = frame.iloc[0].copy()
        other["indicator"] = "Другий показник"
        frame = pd.DataFrame([*frame.to_dict("records"), other.to_dict()])
        legacy = pd.DataFrame([request("5.", "так", indicator="")])
        result = mio.build_mio_goals_tasks_table(frame, legacy)
        self.assertTrue(result.loc[result["Код"].eq("5."), "Факт 2026"].eq("").all())
        result = mio.build_mio_goals_tasks_table(plan(), legacy)
        self.assertEqual(result.iloc[0]["Факт 2026"], "так")


if __name__ == "__main__":
    unittest.main()
