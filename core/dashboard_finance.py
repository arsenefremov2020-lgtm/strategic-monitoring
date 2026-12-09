"""Dashboard-specific financial preparation built on ``core.finance``.

The four source categories are kept distinct throughout Dashboard v2.
"""
from __future__ import annotations

import re
from typing import Any

import pandas as pd

from core import finance as core_finance
from core.config import PLAN_YEARS
from core.dashboard_periods import clean, parse_measure_period
from core.excel_loader import read_excel_sheet

SOURCE_STATE = "Державний бюджет"
SOURCE_MTD = "МТД / кошти партнерів"
SOURCE_OTHER = "Небюджетні / інші"
SOURCE_NONE = "Без фінансування"
FINANCE_SOURCE_CATEGORIES = [SOURCE_STATE, SOURCE_MTD, SOURCE_OTHER, SOURCE_NONE]

_MTD_KEYWORDS = ("мтд", "міжнарод", "партнер", "донор", "єс", "eu", "мбрр", "світов", "грант", "usaid", "undp", "giz", "kfw", "eib", "ebrd")
_OTHER_KEYWORDS = ("небюдж", "власн", "фонд", "страх", "приват", "кредит", "інш")


_PROGRAM_CODE = re.compile(r"(?<!\d)\d{7}(?!\d)")
# Historical program verified in the Accounting Chamber report No. 27-2, 13.10.2026.
_PROGRAM_NAMES_FALLBACK = {"1201350": "Надання грантів для створення або розвитку бізнесу"}


def budget_program_codes(value: Any, year: int | None = None) -> tuple[str, ...]:
    """Read plain, joint and year-specific КПКВК entries from the strategic matrix."""
    raw = clean(value)
    codes = tuple(dict.fromkeys(_PROGRAM_CODE.findall(raw)))
    if year is None or len(codes) < 2:
        return codes
    explicit = re.findall(r"(\d{7})\s*[-–—:]\s*(20\d{2})\b", raw)
    later = re.findall(r"(\d{7})\s*[-–—:]\s*наступн", raw, flags=re.IGNORECASE)
    if len(explicit) == 1 and len(later) == 1 and set(codes) == {explicit[0][0], later[0]}:
        code, first_year = explicit[0]
        first_year = int(first_year)
        return (code,) if year == first_year else (later[0],) if year > first_year else ()
    return codes


def load_budget_program_names() -> dict[str, str]:
    """Read program names from columns C:D of the strategic workbook's КПКВК tab."""
    names = dict(_PROGRAM_NAMES_FALLBACK)
    try:
        source = read_excel_sheet(sheet_name="КПКВК")
    except (ValueError, FileNotFoundError):
        return names
    for code, title in source.iloc[:, 2:4].itertuples(index=False, name=None):
        codes = budget_program_codes(code)
        if len(codes) == 1 and clean(title):
            names[codes[0]] = " ".join(clean(title).split())
    return names


def matrix_plan_amount(value: Any) -> float | None:
    """Read numeric lines and optional explanatory parentheticals, preserving ambiguity."""
    raw_lines = [line.strip() for line in clean(value).splitlines() if line.strip()]
    if not raw_lines:
        return None
    numbers = []
    for line in raw_lines:
        match = re.fullmatch(r"([+-]?\d[\d \u00a0]*(?:[.,]\d+)?)\s*(?:\([^()]*\))?", line)
        if not match:
            return None
        numbers.append(float(match[1].replace(" ", "").replace("\u00a0", "").replace(",", ".")))
    return sum(numbers)


def _needs_plan_review(raw: Any) -> bool:
    return bool(re.search(r"\d", clean(raw))) and matrix_plan_amount(raw) is None


def annual_finance_scope(data: pd.DataFrame, year: int, fin_index: dict) -> pd.DataFrame:
    """Include measures scheduled in the year, plus explicit annual financial data."""
    def included(row):
        start = parse_measure_period(row.get("measure_start_date"))
        end = parse_measure_period(row.get("measure_end_date"), end=True)
        if start is not None and end is not None and start <= year * 10 + 4 and end >= year * 10 + 1:
            return True
        record = fin_index.get((clean(row.get("code")), str(year)), {})
        raw = _matrix_budget(row, year)
        if _needs_plan_review(raw):
            return True
        return any(matrix_plan_amount(value) is not None for value in (
            raw, row.get(f"other_{year}"),
            row.get(f"other_{year}_{'plan' if year == PLAN_YEARS[0] else 'forecast'}"),
            record.get("plan_bln"), record.get("fact_bln"),
        ))

    return data if data.empty else data[data.apply(included, axis=1)].copy()


def _matrix_budget(row, year):
    suffix = "approved" if year == PLAN_YEARS[0] else "forecast"
    canonical = row.get(f"budget_{year}_{suffix}")
    return canonical if clean(canonical) else row.get(f"budget_{year}")


def budget_program_ranking(frame: pd.DataFrame, selected=()) -> pd.DataFrame:
    """Count each measure per program. Keep unallocated joint amounts out of program sums."""
    columns = ["КПКВК", "Бюджетна програма", "Заходів", "План", "Факт"]
    if frame.empty:
        return pd.DataFrame(columns=columns)
    names = load_budget_program_names()
    selected = set(selected)
    entries = []
    for _, row in frame.drop_duplicates("code").iterrows():
        raw = clean(row.get("_finance_kpkvk"))
        codes = budget_program_codes(raw)
        if not raw:
            continue
        amounts = (row.get("_finance_plan_bln"), row.get("_finance_fact_bln"))
        if len(codes) > 1:
            amounts = (None, None)
        for code in codes or ("",):
            if selected and (code or raw) not in selected and raw not in selected:
                continue
            title = names.get(code, "Назву програми не знайдено в довіднику") if code else raw
            entries.append((code or "—", title, row["code"], *amounts))
    if not entries:
        return pd.DataFrame(columns=columns)
    data = pd.DataFrame(entries, columns=["КПКВК", "Бюджетна програма", "code", "План", "Факт"])
    for col in ("План", "Факт"):
        data[col] = pd.to_numeric(data[col], errors="coerce")
    return (
        data.groupby(["КПКВК", "Бюджетна програма"], as_index=False)
        .agg(Заходів=("code", "nunique"), План=("План", lambda v: v.sum(min_count=1)),
             Факт=("Факт", lambda v: v.sum(min_count=1)))
        .sort_values(["Заходів", "КПКВК"], ascending=[False, True], ignore_index=True)
    )


def classify_finance_sources(row: pd.Series | dict[str, Any]) -> list[str]:
    """Return the preserved four Dashboard source categories for one measure.

    A measure may legitimately belong to more than one financed category.
    Annual matrix amounts are considered even when a КПКВК/source label is
    blank, so filtering does not silently lose financed measures.
    """
    categories: list[str] = []

    def _has_numeric_or_text(*keys: str) -> bool:
        for key in keys:
            value = row.get(key)
            if not clean(value):
                continue
            number = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
            if pd.notna(number):
                if float(number) != 0.0:
                    return True
            else:
                return True
        return False

    kpkvk = clean(row.get("budget_kpkvk", row.get("kpkvk", "")))
    has_state_plan = _has_numeric_or_text(
        "plan_bln", "_finance_plan_bln",
        "budget_2026_approved", "budget_2027_forecast", "budget_2028_forecast", "budget_2029_forecast",
        "budget_2026", "budget_2027", "budget_2028", "budget_2029",
    )
    if kpkvk or has_state_plan:
        categories.append(SOURCE_STATE)

    other_raw = clean(row.get("other_source", row.get("_finance_other_source", "")))
    has_other_plan = _has_numeric_or_text(
        "other_2026_plan", "other_2027_forecast", "other_2028_forecast", "other_2029_forecast",
        "other_2026", "other_2027", "other_2028", "other_2029",
    )
    other = other_raw.casefold()
    if other or has_other_plan:
        if other and any(key in other for key in _MTD_KEYWORDS):
            categories.append(SOURCE_MTD)
        else:
            # Unlabelled or unknown non-budget money is kept separate from MTD.
            categories.append(SOURCE_OTHER)
    if not categories:
        categories.append(SOURCE_NONE)
    return list(dict.fromkeys(categories))


def build_finance_frame(snapshot: pd.DataFrame, year: int, fin_index: dict | None = None) -> pd.DataFrame:
    if snapshot is None or snapshot.empty:
        return pd.DataFrame(columns=["code", "plan_bln", "fact_bln", "financial_execution_pct", "finance_categories"])
    fin_index = core_finance.load_financing_data() if fin_index is None else fin_index
    rows = []
    for _, measure in snapshot.drop_duplicates(subset=["code"]).iterrows():
        code = clean(measure.get("code"))
        record = fin_index.get((code, str(int(year)))) or {}
        if not record and int(year) == PLAN_YEARS[0]:
            record = fin_index.get((code, "")) or {}
        # Strategic-matrix annual plan stays authoritative where present.
        matrix_plan = _matrix_budget(measure, int(year))
        matrix_plan_num = matrix_plan_amount(matrix_plan)
        plan = matrix_plan_num if matrix_plan_num is not None else record.get("plan_bln")
        fact = record.get("fact_bln")
        raw_kpkvk = clean(measure.get("budget_kpkvk")) or clean(record.get("kpkvk"))
        codes = budget_program_codes(raw_kpkvk, int(year))
        kpkvk = ", ".join(codes) if budget_program_codes(raw_kpkvk) else raw_kpkvk
        other_source = clean(measure.get("other_source")) or clean(record.get("other_source"))
        financial_pct = core_finance.financial_execution_percent(plan, fact)
        item = {
            "code": code, "name": clean(measure.get("name")),
            "goal_code": clean(measure.get("parent_goal_code", measure.get("goal_code"))),
            "strategic_goal": clean(measure.get("parent_goal_name", measure.get("strategic_goal"))),
            "department": clean(measure.get("resp_main", measure.get("department"))),
            "status": clean(measure.get("status")), "kpkvk": kpkvk,
            "budget_kpkvk": kpkvk, "other_source": other_source,
            "plan_bln": plan, "fact_bln": fact,
            "plan_review": clean(matrix_plan) if matrix_plan_num is None and plan is None and _needs_plan_review(matrix_plan) else "",
            "financial_execution_pct": financial_pct,
            "execution_score": measure.get("execution_score"),
            "elasticity": core_finance.financial_elasticity(financial_pct, measure.get("execution_score")),
        }
        item["finance_categories"] = classify_finance_sources(item)
        rows.append(item)
    return pd.DataFrame(rows)


def finance_kpis(frame: pd.DataFrame) -> dict[str, Any]:
    if frame is None or frame.empty:
        return {"plan_bln": None, "fact_bln": None, "financial_execution_pct": None, "measure_count": 0,
                "source_counts": {category: 0 for category in FINANCE_SOURCE_CATEGORIES}}
    plans = pd.to_numeric(frame["plan_bln"], errors="coerce")
    facts = pd.to_numeric(frame["fact_bln"], errors="coerce")
    total_plan = float(plans.sum(min_count=1)) if plans.notna().any() else None
    total_fact = float(facts.sum(min_count=1)) if facts.notna().any() else None
    source_counts = {category: 0 for category in FINANCE_SOURCE_CATEGORIES}
    for categories in frame.get("finance_categories", pd.Series(index=frame.index, dtype=object)):
        for category in categories if isinstance(categories, list) else []:
            if category in source_counts:
                source_counts[category] += 1
    return {
        "plan_bln": total_plan, "fact_bln": total_fact,
        "financial_execution_pct": core_finance.financial_execution_percent(total_plan, total_fact),
        "measure_count": int(frame["code"].nunique() if "code" in frame else len(frame)),
        "source_counts": source_counts,
    }
