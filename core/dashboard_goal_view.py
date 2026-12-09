"""Visible strategic-goal scores and their supporting calculations."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from core.ui import render_readonly_table

GOAL = "Стратегічна ціль"
METHOD = "Розрахунок"
AVERAGE = "Середнє"
LATEST = "Остання оцінка"
QUARTER = "Квартал оцінки"
CHANGE = "Зміна, в.п."
BASELINE = "Від кварталу"


def goal_comparison_tables(goals: pd.DataFrame, names: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    overview = []
    details = []
    for goal in goals.to_dict("records"):
        code = goal["goal_code"]
        title = f"СЦ {str(code).rstrip('.')} · {names.get(code, goal['goal_name'])}"
        for metric, label in [("by_tasks", "За завданнями"), ("by_measures", "За заходами")]:
            change = goal[f"change_{metric}"]
            row = {
                GOAL: title,
                LATEST: goal[f"latest_{metric}"],
                QUARTER: goal[f"latest_period_{metric}"] or "—",
                CHANGE: change,
                BASELINE: goal[f"first_period_{metric}"] if pd.notna(change) else "—",
            }
            if metric == "by_tasks":
                overview.append(row)
            details.append({**row, METHOD: label, AVERAGE: goal[f"average_{metric}"]})
    return (
        pd.DataFrame(overview, columns=[GOAL, LATEST, QUARTER, CHANGE, BASELINE]),
        pd.DataFrame(details, columns=[GOAL, METHOD, AVERAGE, LATEST, QUARTER, CHANGE, BASELINE]),
    )


def _percent(value) -> str:
    if pd.isna(value):
        return "—"
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",") + "%"


def _change(value) -> str:
    if pd.isna(value):
        return "—"
    rounded = round(float(value), 1)
    if rounded == 0:
        return "0"
    return f"{rounded:+.1f}".rstrip("0").rstrip(".").replace(".", ",")


def render_goal_comparison(goals: pd.DataFrame, names: dict) -> None:
    overview, details = goal_comparison_tables(goals, names)
    st.caption(
        "Оцінка за завданнями. Зміна між першим і останнім кварталами "
        "з оцінкою в обраному періоді."
    )
    table_options = {
        "height": max(300, len(overview) * 76 + 64),
        "max_cell_height": 100,
        "visual_style": "signal",
        "show_index": False,
        "focus_column": LATEST,
        "delta_columns": {CHANGE},
        "formatters": {LATEST: _percent, AVERAGE: _percent, CHANGE: _change},
        "column_alignments": {LATEST: "center", QUARTER: "center", CHANGE: "center", BASELINE: "center"},
    }
    render_readonly_table(overview, **table_options)
    with st.expander("Середнє за період і розрахунки за заходами та завданнями"):
        render_readonly_table(details, **table_options)
