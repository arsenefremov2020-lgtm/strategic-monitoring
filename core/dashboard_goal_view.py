"""Visible strategic-goal scores and their supporting calculations."""
from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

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


_GOAL_PERFORMANCE_STYLE = """
<style>
.goal-performance { container-type: inline-size; display: grid; gap: 10px; width: 100%; }
.goal-performance .goal-row {
    display: grid; gap: 12px 24px; align-items: center;
    padding: 16px 18px; background: #fff; border: 1px solid #dce4f0; border-radius: 12px;
}
.goal-performance .goal-main {
    grid-template-columns: repeat(2, minmax(0, 1fr));
}
.goal-performance .goal-label { grid-column: 1 / -1; min-width: 0; }
.goal-performance .goal-title {
    grid-column: 1 / -1; margin: 0; padding: 0;
    font-size: 0.95rem; font-weight: 650; line-height: 1.4; color: #132c50;
    overflow-wrap: break-word;
}
.goal-performance .goal-track {
    margin-top: 10px; height: 8px; background: #e9eff8; border-radius: 999px; overflow: hidden;
}
.goal-performance .goal-track span {
    display: block; height: 100%; background: #1a62b5; border-radius: inherit;
}
.goal-performance .goal-term { font-size: 0.76rem; color: #526783; line-height: 1.35; }
.goal-performance .goal-value {
    font-size: 1.08rem; font-weight: 700; font-variant-numeric: tabular-nums;
    line-height: 1.4; color: #123b72;
}
.goal-performance .goal-value.goal-up { color: #137247; }
.goal-performance .goal-value.goal-down { color: #ad292f; }
.goal-performance .goal-details { display: grid; gap: 14px; }
.goal-performance .goal-method {
    display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px 12px; background: #f5f8fd; border-radius: 8px; padding: 12px 14px;
}
.goal-performance .goal-method-title { grid-column: 1 / -1; color: #132c50; font-size: 0.86rem; }
@container (min-width: 42rem) {
    .goal-performance .goal-main { grid-template-columns: minmax(0, 1fr) 9rem 9rem; }
    .goal-performance .goal-label { grid-column: auto; }
    .goal-performance .goal-details { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .goal-performance .goal-method { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
</style>
"""


def _goal_metric(label: str, value: str, quarter: str = "", css_class: str = "") -> str:
    return (
        f'<div><div class="goal-term">{escape(label)}</div>'
        f'<div class="goal-value {css_class}">{escape(value)}</div>'
        f'<div class="goal-term">{escape(quarter)}</div></div>'
    )


def _score_metrics(row: dict) -> str:
    delta = _change(row[CHANGE])
    change_class = "goal-up" if delta.startswith("+") else "goal-down" if delta.startswith("-") else ""
    return (
        _goal_metric(LATEST, _percent(row[LATEST]), row[QUARTER] if pd.notna(row[LATEST]) else "")
        + _goal_metric(
            "Зміна",
            f"{delta} в.п." if pd.notna(row[CHANGE]) else delta,
            f"від {row[BASELINE]}" if pd.notna(row[CHANGE]) else "",
            change_class,
        )
    )


def _goal_bar(value) -> str:
    if pd.isna(value):
        return ""
    width = min(100.0, max(0.0, float(value)))
    return f'<div class="goal-track" aria-hidden="true"><span style="width:{width:.3f}%"></span></div>'


def render_goal_comparison(goals: pd.DataFrame, names: dict) -> None:
    overview, details = goal_comparison_tables(goals, names)
    st.caption(
        "Оцінка за завданнями, шкала від 0 до 100%. Зміна між першим і останнім кварталами "
        "з оцінкою в обраному періоді."
    )
    overview_rows = [
        '<article class="goal-row goal-main">'
        f'<div class="goal-label"><h4 class="goal-title">{escape(row[GOAL])}</h4>'
        f'{_goal_bar(row[LATEST])}</div>{_score_metrics(row)}</article>'
        for row in overview.to_dict("records")
    ]
    st.html(_GOAL_PERFORMANCE_STYLE + '<div class="goal-performance">' + "".join(overview_rows) + "</div>")

    with st.expander("Середнє за період і розрахунки за заходами та завданнями"):
        detail_rows = []
        for title, group in details.groupby(GOAL, sort=False):
            methods = [
                '<div class="goal-method">'
                f'<strong class="goal-method-title">{escape(row[METHOD])}</strong>'
                f'{_goal_metric(AVERAGE, _percent(row[AVERAGE]))}{_score_metrics(row)}</div>'
                for row in group.to_dict("records")
            ]
            detail_rows.append(
                '<article class="goal-row">'
                f'<h4 class="goal-title">{escape(title)}</h4>'
                f'<div class="goal-details">{"".join(methods)}</div></article>'
            )
        st.html('<div class="goal-performance">' + "".join(detail_rows) + "</div>")
