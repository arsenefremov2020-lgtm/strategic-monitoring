"""Infographic data from the filtered annual MіO calculation."""
from dataclasses import dataclass
import re

import pandas as pd

from core.dashboard_portfolio import canonical_documents
from core.deputies import split_department_indices
from core.mio_shared import (
    ST_DONE, ST_NOTDONE, ST_NOTYET, ST_PARTIAL,
    code_sort_key, numeric_percent, raw_value, summarize_financing,
)

INFOGRAPHICS = ("Інфографіка цілей", "Інфографіка завдань")
PLANNED = "Заходів у вибірці"
COMPLETED = "Виконано заходів"


@dataclass(frozen=True)
class Indicator:
    name: str
    fact: object
    progress: float | None
    target: object


@dataclass(frozen=True)
class Outcomes:
    planned: int
    done: int
    partial: int
    not_done: int
    not_yet: int
    high: int
    medium: int
    low: int
    unscored: int


@dataclass(frozen=True)
class Task:
    code: str
    name: str
    indicators: tuple[Indicator, ...]
    progress: float | None
    execution: float | None
    outcomes: Outcomes


@dataclass(frozen=True)
class Goal:
    code: str
    name: str
    tasks: tuple[Task, ...]
    indicators: tuple[Indicator, ...]
    execution: float | None
    progress: float | None
    integral: float | None
    outcomes: Outcomes
    departments: int
    documents: int
    budget_programs: int


@dataclass(frozen=True)
class Infographics:
    year: int
    goals: tuple[Goal, ...]
    budget_programs: int
    budget_plan_bln: float | None
    budget_execution: float | None


def _by_code(frame, key):
    if frame.empty:
        return {}
    return {raw_value(row[key]): row for row in frame.to_dict("records")}


def _outcomes(rows):
    values = [numeric_percent(row["Бал · РІК"]) for row in rows]
    valid = [value for value in values if value is not None]
    statuses = [row["Кінцевий результат"] for row in rows]
    return Outcomes(
        len(rows), statuses.count(ST_DONE), statuses.count(ST_PARTIAL),
        statuses.count(ST_NOTDONE), statuses.count(ST_NOTYET),
        sum(value >= .9 for value in valid), sum(.5 <= value < .9 for value in valid),
        sum(value < .5 for value in valid), len(values) - len(valid),
    )


def _budget_programs(measures):
    codes = {code for text in measures.get("kpkvk", ()) for code in re.findall(r"\b\d{7}\b", raw_value(text))}
    return len(codes)


def build_infographics(plan, measures, hierarchy, indicators, integral_detail, integral, financing, year):
    """Reuse the MіO stages and keep every goal represented by the selection."""
    measure_rows = _by_code(measures, "Захід")
    hierarchy_rows = _by_code(hierarchy, "Код")
    integral_rows = _by_code(integral, "Код")
    task_progress = {
        raw_value(row["Код"]): numeric_percent(row[f"j_{year}"])
        for row in integral_detail.to_dict("records") if row["is_task_anchor"]
    }
    indicator_rows = {}
    for row in indicators.to_dict("records"):
        indicator_rows.setdefault(raw_value(row["Код"]), []).append(Indicator(
            raw_value(row["Індикатор"]), row[f"Факт {year}"], numeric_percent(row[f"Оцінка {year}"]),
            row["Ціль 2028"],
        ))
    measure_plan = plan.loc[plan["object_type"].eq("measure")]
    active_plan = measure_plan.loc[measure_plan["code"].map(raw_value).isin(measure_rows)].copy()
    active_plan["__code"] = active_plan["code"].map(raw_value)
    eligible = set(hierarchy_rows) | set(indicator_rows)

    def execution(code):
        score = numeric_percent(hierarchy_rows.get(code, {}).get("Бал · РІК"))
        return None if score is None else 100 * score

    goals, tasks = (
        _by_code(plan.loc[plan["object_type"].eq(level)], "code") for level in ("goal", "task")
    )
    results = []
    for code in sorted(goals, key=code_sort_key):
        if not code or not any(child.startswith(code) for child in eligible):
            continue
        task_blocks = []
        for task_code in sorted(tasks, key=code_sort_key):
            if task_code not in eligible or not task_code.startswith(code):
                continue
            task_measures = [row for key, row in measure_rows.items() if key.startswith(task_code)]
            task_blocks.append(Task(
                task_code, raw_value(tasks[task_code]["name"]), tuple(indicator_rows.get(task_code, ())),
                task_progress.get(task_code), execution(task_code), _outcomes(task_measures),
            ))
        goal_plan = active_plan.loc[active_plan["__code"].str.startswith(code)]
        depts = {
            dept for value in goal_plan.reindex(columns=["resp_main", "resp_co_1", "resp_co_2"]).to_numpy().flat
            for dept in split_department_indices(value)
        }
        summary = integral_rows.get(code, {})
        results.append(Goal(
            code, raw_value(goals[code]["name"]), tuple(task_blocks), tuple(indicator_rows.get(code, ())),
            execution(code), numeric_percent(summary.get(f"Прогрес {year}")),
            numeric_percent(summary.get(f"Інтеграл {year}")),
            _outcomes([measure_rows[key] for key in goal_plan["__code"].unique()]),
            len(depts), len(canonical_documents(goal_plan)), _budget_programs(goal_plan),
        ))
    budget_plan, _, budget_execution = summarize_financing(financing)
    return Infographics(year, tuple(results), _budget_programs(active_plan), budget_plan,
                        None if budget_execution is None else min(100.0, budget_execution))


def infographic_frame(report, *, goals):
    """Tabular values for CSV and the editable/print report formats."""
    def metrics(block):
        o = block.outcomes
        return o.planned, o.done, o.partial, o.not_done, o.not_yet, o.high, o.medium, o.low, o.unscored

    columns = [
        PLANNED, COMPLETED, "Частково виконано", "Не виконано", "Не настав час",
        "≥90%", "50–<90%", "<50%", "Без числової оцінки",
    ]
    if goals:
        return pd.DataFrame(
            [(goal.code, goal.name, len(goal.tasks), *metrics(goal), goal.execution, goal.progress,
              goal.integral, goal.budget_programs, goal.departments, goal.documents) for goal in report.goals],
            columns=["Стратегічна ціль", "Назва", "Завдань", *columns, "Річний бал, %",
                     "Прогрес показників, %", "Інтегральна оцінка, %", "Бюджетних програм", "Підрозділів", "НПА"],
        )
    return pd.DataFrame(
        [(task.code, task.name, goal.code, *metrics(task), task.execution, task.progress)
         for goal in report.goals for task in goal.tasks],
        columns=["Завдання", "Назва", "Стратегічна ціль", *columns, "Річний бал, %", "Прогрес показників, %"],
    )
