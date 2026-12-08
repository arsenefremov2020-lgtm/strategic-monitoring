"""Read the approved strategic matrix and expose the common plan fields."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.config import FILE_PATH, SHEET_NAME
from core.excel_loader import read_excel_sheet
from core.deputies import get_deputy_minister_by_main_ssp, matches_deputies
from core.text_utils import (  # noqa: F401 — реекспорт для сумісності
    raw_value,
    clean_value,
    strip_leading_code,
    extract_ssp_index,
)


# Синоніми: канонічна колонка → додаткові імена тієї самої колонки
_ALIASES = {
    "fact_2025": ["expected_2025"],
    "strategic_target_2028": ["target_2028_end"],
    "strategic_target_2034": ["target_2034"],
    "resp_main": ["department"],
    "resp_co_1": ["department_co_1", "co_executor"],
    "resp_co_2": ["department_co_2"],
    "measure_start_date": ["start_period", "start_date_plan"],
    "measure_end_date": ["end_period", "end_date_plan"],
    "budget_kpkvk": ["kpkvk", "finance_y", "kpkvk_code_raw"],
    "budget_2026_approved": ["budget_2026", "fin_plan_2026", "finance_z"],
    "budget_2027_forecast": ["budget_2027", "fin_plan_2027", "finance_aa"],
    "budget_2028_forecast": ["budget_2028", "fin_plan_2028", "finance_ab"],
    "budget_2029_forecast": ["budget_2029", "fin_plan_2029"],
    "other_source": ["fin_other_source", "finance_ac"],
    "other_2026_plan": ["other_2026", "finance_ad"],
    "other_2027_forecast": ["other_2027", "finance_ae"],
    "other_2028_forecast": ["other_2028", "finance_af"],
    "other_2029_forecast": ["other_2029"],
}


_MATRIX_FIELDS = (
    "type_marker",
    "code",
    "name",
    "product_type",
    "indicator",
    "unit",
    "base_2021",
    "fact_2024",
    "fact_2025",
    "target_2026",
    "target_2027",
    "target_2028",
    "target_2029",
    "strategic_target_2028",
    "strategic_target_2034",
    "source_global",
    "source_national",
    "resp_main",
    "resp_co_1",
    "resp_co_2",
    "executor_names",
    "deputy_minister",
    "measure_period_years",
    "measure_start_date",
    "measure_end_date",
    "budget_kpkvk",
    "budget_2026_approved",
    "budget_2027_forecast",
    "budget_2028_forecast",
    "budget_2029_forecast",
    "other_source",
    "other_2026_plan",
    "other_2027_forecast",
    "other_2028_forecast",
    "other_2029_forecast",
)
_PLAN_CODE = r"[0-9]+(?:\.[0-9]+){0,2}\."


@st.cache_data(ttl=300)
def load_strat_matrix():
    source_df = read_excel_sheet(FILE_PATH, SHEET_NAME)
    if (
        source_df.shape[0] < 9
        or source_df.shape[1] < len(_MATRIX_FIELDS)
        or tuple(raw_value(source_df.iloc[4, col]) for col in range(9, 13))
        != ("2026", "2027", "2028", "2029")
    ):
        raise ValueError(f"Аркуш «{SHEET_NAME}» не відповідає формату плану 2026–2029.")

    result = source_df.iloc[8:, :len(_MATRIX_FIELDS)].copy()
    result.columns = _MATRIX_FIELDS
    result["code"] = result["code"].map(raw_value)
    result = result[result["code"].str.fullmatch(_PLAN_CODE)].copy()
    result["type_marker"] = result["type_marker"].map(raw_value)
    result["deputy_minister_raw"] = result["resp_main"].map(get_deputy_minister_by_main_ssp)

    depth = result["code"].str.count(r"\.")
    named = result["name"].map(raw_value).ne("")
    result["object_type"] = depth.map({1: "goal_indicator", 2: "task_indicator", 3: "measure"})
    result.loc[named & depth.eq(1), "object_type"] = "goal"
    result.loc[named & depth.eq(2), "object_type"] = "task"

    goal_names = result.loc[result["object_type"].eq("goal")].set_index("code")["name"]
    task_names = result.loc[result["object_type"].eq("task")].set_index("code")["name"]
    measure_codes = result.loc[result["object_type"].eq("measure"), "code"]
    if not (goal_names.index.is_unique and task_names.index.is_unique and measure_codes.is_unique):
        raise ValueError(f"Аркуш «{SHEET_NAME}» містить повторні коди цілей, завдань або заходів.")

    result["parent_goal_code"] = result["code"].str.extract(r"^([0-9]+\.)", expand=False)
    result["parent_task_code"] = result["code"].str.extract(r"^([0-9]+\.[0-9]+\.)", expand=False)
    result["parent_goal_name"] = result["parent_goal_code"].map(goal_names)
    result["parent_task_name"] = result["parent_task_code"].map(task_names)
    orphan = result["parent_goal_name"].isna() | (depth.ge(2) & result["parent_task_name"].isna())
    if orphan.any():
        codes = ", ".join(result.loc[orphan, "code"].unique())
        raise ValueError(f"У матриці немає батьківської цілі або завдання для кодів: {codes}.")
    result[["parent_task_code", "parent_task_name"]] = result[
        ["parent_task_code", "parent_task_name"]
    ].fillna("")

    # Один фізичний рядок Excel може одночасно бути заголовком Цілі/Завдання
    # і містити ПЕРШИЙ індикатор цієї Цілі/Завдання. Раніше такий індикатор
    # губився, бо object_type міг мати лише одне значення. Зберігаємо
    # структурний рядок як є і породжуємо додатковий логічний indicator-row.
    def _meaningful_indicator(value) -> bool:
        text = raw_value(value).strip()
        if not text or text.lower() in {"nan", "none", "null"}:
            return False
        # Декоративні лапки/риски/розділювачі не є індикаторами.
        semantic = "".join(ch for ch in text if ch.isalnum())
        return bool(semantic)

    result["_source_order"] = range(len(result))
    synthetic_indicators = []
    for _, row in result.iterrows():
        obj_type = raw_value(row.get("object_type"))
        if obj_type not in {"goal", "task"} or not _meaningful_indicator(row.get("indicator")):
            continue
        indicator_row = row.copy()
        indicator_row["object_type"] = "goal_indicator" if obj_type == "goal" else "task_indicator"
        indicator_row["type_marker"] = ""
        indicator_row["_source_order"] = float(row.get("_source_order", 0)) + 0.1
        if obj_type == "goal":
            indicator_row["parent_goal_code"] = raw_value(row.get("code"))
            indicator_row["parent_goal_name"] = raw_value(row.get("name"))
            indicator_row["parent_task_code"] = ""
            indicator_row["parent_task_name"] = ""
        else:
            indicator_row["parent_task_code"] = raw_value(row.get("code"))
            indicator_row["parent_task_name"] = raw_value(row.get("name"))
        synthetic_indicators.append(indicator_row)

    if synthetic_indicators:
        result = pd.concat(
            [result, pd.DataFrame(synthetic_indicators)],
            ignore_index=True,
            sort=False,
        )

    indicator_mask = result["object_type"].isin(["goal_indicator", "task_indicator"])
    if indicator_mask.any():
        result = result[~indicator_mask | result["indicator"].map(_meaningful_indicator)].copy()

    # Стабільний порядок: структурний рядок, а одразу після нього — його
    # синтетичний перший індикатор; решта логічних рядків зберігають порядок.
    result = result.sort_values("_source_order", kind="stable").drop(columns=["_source_order"])
    result = result.reset_index(drop=True)

    # ── Синоніми (та сама фізична колонка під історичними іменами) ──
    for canonical, aliases in _ALIASES.items():
        for alias in aliases:
            result[alias] = result[canonical]

    return result


def measure_name_by_code(strat_df) -> dict:
    """{код заходу → поточна назва} — для звірки знімків назв у поданнях."""
    result = {}
    if strat_df is None or strat_df.empty:
        return result
    measures = strat_df[strat_df["object_type"] == "measure"]
    for _, m in measures.iterrows():
        code = raw_value(m.get("code"))
        if code and code not in result:
            result[code] = raw_value(m.get("name"))
    return result


def plan_for_deputies(plan: pd.DataFrame, selected: list[str]) -> pd.DataFrame:
    """Keep matching measures and the goal/task branches they belong to."""
    if not selected or plan.empty:
        return plan
    measure_rows = plan["object_type"].eq("measure")
    measures = plan.loc[measure_rows]
    matching = measures[measures["deputy_minister_raw"].map(
        lambda value: matches_deputies(value, selected)
    )]
    goal_rows = plan["object_type"].isin(["goal", "goal_indicator"])
    task_rows = plan["object_type"].isin(["task", "task_indicator"])
    return plan[
        (measure_rows & plan["code"].isin(matching["code"]))
        | (goal_rows & plan["parent_goal_code"].isin(matching["parent_goal_code"]))
        | (task_rows & plan["parent_task_code"].isin(matching["parent_task_code"]))
    ].copy()
