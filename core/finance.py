"""Спільні фінансові розрахунки для «Оцінки МіО» та Dashboard.

Модуль є єдиною точкою читання фактичного освоєння бюджету з окремого
Excel-файлу та обчислення фінансового виконання/еластичності. Він не
імпортує сторінки застосунку й зберігає формули режиму «МіО Фінансування».
"""

from __future__ import annotations

import math
import re
from numbers import Real
from pathlib import Path
from typing import Any
from zipfile import BadZipFile

import pandas as pd

from core.config import PLAN_YEARS

FIN_FILE_PATH = "БП під моніторинг СП.xlsx"
OTHER_SHEET = "МТД та інші джерела"
FIN_SHEET_CANDIDATES = ["МіО Фінансування (Новий)", "МіО Фінансування", "Фінансування", "БП", "Sheet1", "Аркуш1"]
FIN_CODE_KEYS = [
    "код заходу",
    "код",
    "захід",
    "strat_code",
    "measure_code",
    "code",
    "кпкв код",
]
FIN_YEAR_KEYS = ["рік", "year", "звітний рік"]
FIN_KPKVK_KEYS = ["кпквк", "kpkvk", "kpkv", "код кпквк", "бюджетна програма"]
FIN_SOURCE_KEYS = [
    "інше джерело фінансування",
    "інше джерело",
    "джерело фінансування",
    "other_source",
    "fin_source",
    "джерело",
]
FIN_PLAN_KEYS = [
    "план (млрд грн)",
    "план, млрд грн",
    "план млрд грн",
    "план млрд",
    "план",
    "plan",
    "fin_plan",
    "fin_plan_bln",
]
FIN_FACT_KEYS = [
    "факт (млрд грн)",
    "факт, млрд грн",
    "факт млрд грн",
    "факт млрд",
    "факт",
    "fact",
    "fin_fact",
    "fin_fact_bln",
]


def raw_value(value: Any) -> str:
    """Локальна копія нормалізації, яку використовувала «Оцінка МіО»."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass
    return str(value).strip()


def is_empty(value: Any) -> bool:
    text = raw_value(value).lower().replace(" ", "")
    return text in ["", "nan", "none", "н.д.", "нд", "-", "—"]


def parse_number(value: Any) -> float | None:
    text = raw_value(value)
    if is_empty(text):
        return None
    text = text.replace("\u00a0", " ").replace("%", "").replace(",", ".")
    text = re.sub(r"[^0-9.\-]", "", text)
    if text in ["", ".", "-", "-."]:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _fin_norm_header(value):
    """Нормалізує заголовок колонки: нижній регістр, без зайвих пробілів/переносів."""
    t = raw_value(value).lower().replace("\n", " ").replace("\xa0", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _fin_match_col(columns, candidates):
    """Шукає колонку, чий нормалізований заголовок збігається/містить кандидата."""
    norm = {_fin_norm_header(c): c for c in columns}
    for cand in candidates:                      # точний збіг
        if cand in norm:
            return norm[cand]
    for cand in candidates:                      # частковий збіг (план/факт + рік)
        for nk, orig in norm.items():
            if nk.startswith(cand) or cand in nk:
                return orig
    return None


def _fin_year_columns(columns):
    """Для широкого формату: знаходить пари (рік → колонка плану/факту)."""
    plan_by_year, fact_by_year = {}, {}
    for c in columns:
        nk = _fin_norm_header(c)
        m = re.search(r"(20\d{2})", nk)
        if not m:
            continue
        yr = m.group(1)
        if nk.startswith("план") or "план" in nk:
            plan_by_year[yr] = c
        elif nk.startswith("факт") or "факт" in nk:
            fact_by_year[yr] = c
    return plan_by_year, fact_by_year


def funding_text(value):
    text = raw_value(value)
    return "" if text.casefold() in {"х", "x", "-", "–", "—", "н/д", "н.д."} else text


def _measure_key(code):
    code = raw_value(code)
    if re.fullmatch(r"\d+\.\d+\.\d+\.?", code):
        return code.rstrip(".") + "."
    return code


def matrix_plan_amount(value: Any) -> float | None:
    """Read numeric lines and optional explanatory parentheticals, preserving ambiguity."""
    if isinstance(value, Real):
        return _form_amount(value)
    raw_lines = [line.strip() for line in raw_value(value).splitlines() if line.strip()]
    if not raw_lines:
        return None
    numbers = []
    for line in raw_lines:
        match = re.fullmatch(r"([+-]?\d[\d \u00a0]*(?:[.,]\d+)?)\s*(?:\([^()]*\))?", line)
        if not match:
            return None
        numbers.append(float(match[1].replace(" ", "").replace("\u00a0", "").replace(",", ".")))
    total = sum(numbers)
    return total if math.isfinite(total) else None


def _form_amount(value):
    if isinstance(value, bool):
        return None
    if isinstance(value, Real):
        return float(value) if math.isfinite(value) else None
    text = raw_value(value).replace("−", "-")
    if not re.fullmatch(r"[+-]?(?:\d+(?:[,.]\d+)?|[,.]\d+)", text):
        return None
    number = float(text.replace(",", "."))
    return number if math.isfinite(number) else None


def _read_funding_sheet(xls, sheet):
    if sheet == "МіО Фінансування (Новий)":
        layout = xls.parse(sheet, header=None)
        offsets = {year: 5 + 6 * pos for pos, year in enumerate(PLAN_YEARS)}
        if len(layout) > 3 and all(
            offset + 1 < layout.shape[1]
            and _form_amount(layout.iloc[1, offset]) == year
            and "факт" in raw_value(layout.iloc[2, offset + 1]).casefold()
            for year, offset in offsets.items()
        ):
            return {
                (_measure_key(row[2]), str(year)): {
                    "kpkvk": raw_value(row[4]),
                    "plan_bln": _form_amount(row[offset]),
                    "fact_bln": _form_amount(row[offset + 1]),
                }
                for row in layout.iloc[4:].itertuples(index=False, name=None)
                if re.fullmatch(r"\d+\.\d+\.\d+\.?", raw_value(row[2]))
                for year, offset in offsets.items()
            }

    df = xls.parse(sheet)
    k_code = _fin_match_col(df.columns, FIN_CODE_KEYS)
    if df.empty or not k_code:
        return {}
    k_year = _fin_match_col(df.columns, FIN_YEAR_KEYS)
    k_kpkvk = _fin_match_col(df.columns, FIN_KPKVK_KEYS)
    k_src = _fin_match_col(df.columns, FIN_SOURCE_KEYS)
    k_notes = _fin_match_col(df.columns, ["примітки до плану"])
    plan_cols, fact_cols = _fin_year_columns(df.columns)
    years = sorted(set(plan_cols) | set(fact_cols))
    wide = not k_year and bool(years)
    if not wide:
        k_plan = _fin_match_col(df.columns, FIN_PLAN_KEYS)
        k_fact = _fin_match_col(df.columns, FIN_FACT_KEYS)
    index = {}
    for _, row in df.iterrows():
        code = _measure_key(row.get(k_code))
        if not code:
            continue
        raw_year = raw_value(row.get(k_year))
        year_match = re.search(r"20\d{2}", raw_year)
        row_years = years if wide else [year_match[0] if year_match else raw_year]
        for year in row_years:
            notes = raw_value(row.get(k_notes))
            note = "\n".join(
                line.removeprefix(f"{year} — ") for line in notes.splitlines()
                if line.startswith(f"{year} — ")
            )
            index[code, year] = {
                "kpkvk": funding_text(row.get(k_kpkvk)),
                "other_source": funding_text(row.get(k_src)),
                "plan_bln": _form_amount(row.get(plan_cols.get(year) if wide else k_plan)),
                "fact_bln": _form_amount(row.get(fact_cols.get(year) if wide else k_fact)),
                "plan_note": note,
            }
    return index


def load_financing_data(path: str | Path | None = None):
    """Load one budget and one nonbudget record per measure and year."""
    try:
        with pd.ExcelFile(FIN_FILE_PATH if path is None else path, engine="openpyxl") as xls:
            budget_sheet = next(
                (sheet for sheet in FIN_SHEET_CANDIDATES if sheet in xls.sheet_names),
                next((sheet for sheet in xls.sheet_names if sheet != OTHER_SHEET), None),
            )
            index = _read_funding_sheet(xls, budget_sheet) if budget_sheet else {}
            if OTHER_SHEET in xls.sheet_names:
                for key, record in _read_funding_sheet(xls, OTHER_SHEET).items():
                    index.setdefault(key, {})["other"] = record
            return index
    except (OSError, ValueError, KeyError, BadZipFile):
        return {}


def funding_record(fin_index, code, year):
    """An undated legacy record belongs to the initial reporting year only."""
    code = _measure_key(code)
    if int(year) == PLAN_YEARS[0]:
        return fin_index.get((code, str(year))) or fin_index.get((code, ""), {})
    return fin_index.get((code, str(year)), {})


def annual_funding(measure, record, year):
    """Resolve both funding sources without treating source notes as amounts."""
    initial_year = year == PLAN_YEARS[0]
    state_suffix = "approved" if initial_year else "forecast"
    other_suffix = "plan" if initial_year else "forecast"
    state_raw = next((funding_text(measure.get(key)) for key in (
        f"budget_{year}_{state_suffix}", f"budget_{year}", f"fin_plan_{year}",
    ) if funding_text(measure.get(key))), "")
    other_raw = next((funding_text(measure.get(key)) for key in (
        f"other_{year}_{other_suffix}", f"other_{year}",
    ) if funding_text(measure.get(key))), "")
    other_record = record.get("other", {})
    kpkvk = (funding_text(measure.get("budget_kpkvk")) or funding_text(measure.get("kpkvk"))
             or funding_text(record.get("kpkvk")))
    other_source = (funding_text(measure.get("other_source")) or funding_text(measure.get("fin_other_source"))
                    or funding_text(other_record.get("other_source")) or funding_text(record.get("other_source")))
    state_plan, other_plan = matrix_plan_amount(state_raw), matrix_plan_amount(other_raw)
    state = {
        "plan_bln": record.get("plan_bln") if state_plan is None else state_plan,
        "fact_bln": record.get("fact_bln"),
        "plan_note": record.get("plan_note") or (state_raw if state_plan is None else ""),
    }
    other = {
        "plan_bln": other_record.get("plan_bln") if other_plan is None else other_plan,
        "fact_bln": other_record.get("fact_bln"),
        "plan_note": other_record.get("plan_note") or (other_raw if other_plan is None else ""),
    }
    return kpkvk, other_source, state, other


def financial_execution_percent(plan_bln, fact_bln):
    """% фінансового виконання = факт / план × 100."""
    if plan_bln is not None and plan_bln > 0 and fact_bln is not None:
        return fact_bln / plan_bln * 100.0
    return None


def annual_score_percent(annual_score):
    """Стан виконання заходу, % = річний бал заходу × 100."""
    if isinstance(annual_score, (int, float)):
        return annual_score * 100.0
    return annual_score


def financial_elasticity(financial_execution_pct, state_execution_pct, *, include_zero=False):
    """Compare finance with annual completion, preserving the legacy budget rule."""
    if (financial_execution_pct is not None and (include_zero or financial_execution_pct != 0)
            and isinstance(state_execution_pct, (int, float))
            and math.isfinite(state_execution_pct) and state_execution_pct > 0):
        return financial_execution_pct / state_execution_pct
    return None


def calculate_financial_metrics(plan_bln, fact_bln, annual_score):
    """Повертає фінансове виконання, стан виконання та еластичність заходу."""
    financial_execution_pct = financial_execution_percent(plan_bln, fact_bln)
    state_execution_pct = annual_score_percent(annual_score)
    return {
        "financial_execution_pct": financial_execution_pct,
        "state_execution_pct": state_execution_pct,
        "elasticity": financial_elasticity(financial_execution_pct, state_execution_pct),
    }
