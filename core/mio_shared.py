from __future__ import annotations

import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from core.config import PLAN_YEARS
from core.periods import parse_period, period_number, quarter_key
from core.text_utils import names_match, normalize_name



@dataclass(frozen=True)
class MioYearSummary:
    """Typed annual MIO summary.

    The fields deliberately distinguish raw methodological components from the
    final integral so a weighted contribution can never be consumed as the
    integral by a UI caller. Values are percentages on the 0-100 scale.
    """

    year: int
    goal_count: int
    average_integral: float | None
    average_measure_execution: float | None
    average_task_score: float | None
    average_strategic_progress: float | None


def _mean_numeric(frame: pd.DataFrame, column: str) -> float | None:
    if frame is None or frame.empty or column not in frame.columns:
        return None
    values = pd.to_numeric(frame[column], errors="coerce").dropna()
    return float(values.mean()) if not values.empty else None


def summarize_integral_goals(goals_df: pd.DataFrame, year: int) -> MioYearSummary:
    """Return the exact annual MIO values used by the integral page.

    This is the only supported accessor for the compact MIO KPI strip on other
    pages.  Callers receive semantically named fields rather than looking up
    arbitrary columns such as a 20% weighted component.
    """

    year = int(year)
    frame = goals_df.copy() if isinstance(goals_df, pd.DataFrame) else pd.DataFrame()
    integral_col = f"Інтеграл {year}"
    measure_col = f"Заходи {year}"
    task_col = f"Завдання {year}"
    progress_col = f"Прогрес {year}"
    valid_integrals = pd.to_numeric(frame.get(integral_col, pd.Series(dtype=float)), errors="coerce").dropna()
    return MioYearSummary(
        year=year,
        goal_count=int(len(valid_integrals)),
        average_integral=float(valid_integrals.mean()) if not valid_integrals.empty else None,
        average_measure_execution=_mean_numeric(frame, measure_col),
        average_task_score=_mean_numeric(frame, task_col),
        average_strategic_progress=_mean_numeric(frame, progress_col),
    )


def raw_value(value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    try:
        if pd.isna(value):
            return ""
    except Exception:
        pass
    return str(value).strip()



def measure_name_by_code(strat_df: pd.DataFrame) -> dict[str, str]:
    result: dict[str, str] = {}
    if strat_df is None or strat_df.empty or "object_type" not in strat_df.columns:
        return result
    measures = strat_df[strat_df["object_type"] == "measure"]
    for _, row in measures.iterrows():
        code = raw_value(row.get("code"))
        if code and code not in result:
            result[code] = raw_value(row.get("name"))
    return result

def is_empty(value):
    text = raw_value(value).lower().replace(" ", "")
    return text in ["", "nan", "none", "н.д.", "нд", "-", "—"]



def parse_number(value):
    """Read a single numeric value, including Ukrainian decimal notation."""
    if isinstance(value, bool):
        return None
    text = re.sub(r"\s+", "", raw_value(value)).replace("−", "-")
    if not re.fullmatch(r"[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)%?", text):
        return None
    number = float(text.removesuffix("%").replace(",", "."))
    if not math.isfinite(number):
        return None
    return number / 100 if text.endswith("%") else number


def is_yes_no_unit(unit):
    return re.sub(r"\s+", "", raw_value(unit).casefold()) == "так/ні"


def code_sort_key(value):
    """Natural numeric sort for codes like 1., 1.1., 1.1.1."""
    text = raw_value(value)
    nums = re.findall(r"\d+", text)
    if not nums:
        return (9999, text)
    return tuple(int(x) for x in nums) + tuple([0] * max(0, 5 - len(nums)))


ST_DONE     = "Виконано"


ST_PARTIAL  = "Частково виконано"


ST_NOTDONE  = "Не виконано"


ST_NOTYET   = "Не настав час"


ST_OBSOLETE = "Втратило актуальність"


MIO_PERIODS = [
    ("I квартал",   "I"),
    ("I півріччя",  "II"),
    ("9 місяців",   "III"),
    ("РІК",         "IV"),
]





def normalize_period_status(value):
    """Shared normalization matching the current core.statuses model categories."""
    t = raw_value(value).lower().replace("’", "'")
    if not t or t in {"nan", "none", "-", "—", "н.д.", "нд"}:
        return ""
    if "втрат" in t and "актуальн" in t:
        return ST_OBSOLETE
    if "не настав" in t or "не настало" in t or "не настане" in t or "термін не настав" in t:
        return ST_NOTYET
    if "частков" in t:
        return ST_PARTIAL
    if ("виконується" in t or "не викон" in t or "не розпоч" in t or "простроч" in t
            or "потребує уваги" in t or "не подано" in t or t == "ні"):
        return ST_NOTDONE
    if t == ST_DONE.lower() or t == "так" or t == "виконано":
        return ST_DONE
    canonical = {x.lower(): x for x in (ST_DONE, ST_PARTIAL, ST_NOTDONE, ST_NOTYET, ST_OBSOLETE)}
    return canonical.get(t, "")



_NO_VALUE = {"", "х", "x", "н.д.", "н.д"}
_NO_YEAR = "Немає оцінки"
_OVERDUE = "Прострочено - продовжується виконання"


def mio_fact_plan_ratio(unit, s1, s2, s3, year_fact, plan):
    """Annual achievement on the 0–100 scale (М_заходи column Q)."""
    if ST_OBSOLETE in (s1, s2, s3):
        return "в/а"
    actual = raw_value(year_fact).casefold()
    target = raw_value(plan).casefold()
    if not actual:
        return "х"
    binary = is_yes_no_unit(unit)
    fact = parse_number(year_fact)
    if (binary and actual not in {"так", "ні"}) or (not binary and fact is None):
        return "Помилка: факт"
    if target in _NO_VALUE:
        return "х"
    if binary:
        if target != "так":
            return "Помилка: план"
        return 100.0 if actual == "так" else 0.0
    plan_num = parse_number(plan)
    if plan_num is None:
        return "Помилка: план"
    if plan_num <= 0:
        return "Помилка: план ≤ 0"
    return min(100.0, fact / plan_num * 100)


def _numeric_status(score):
    if score >= 1:
        return ST_DONE
    if score >= 0.75:
        return ST_PARTIAL
    return ST_NOTDONE


def _date_period(value):
    """Accept a quarter label, a date value, or a Sheets/Excel serial date."""
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        if not 20000 <= value <= 85000:
            return None
        stamp = pd.Timestamp("1899-12-30") + pd.Timedelta(days=value)
        return period_number(stamp.year, stamp.quarter)
    if isinstance(value, pd.Timestamp) or hasattr(value, "month"):
        if pd.isna(value):
            return None
        return period_number(value.year, (value.month - 1) // 3 + 1)
    parsed = parse_period(value)
    if parsed is not None:
        return parsed
    text = raw_value(value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:[T ].*)?|\d{1,2}[./]\d{1,2}[./]\d{4}", text):
        stamp = pd.to_datetime(text, dayfirst=not bool(re.match(r"^\d{4}-", text)), errors="coerce")
        return None if pd.isna(stamp) else period_number(stamp.year, stamp.quarter)
    return None


def _start_year(value):
    period = _date_period(value)
    if period is not None:
        return period // 10
    match = re.search(r"20\d{2}", raw_value(value))
    return int(match.group()) if match else None


def measure_planned_in_year(measure, year):
    start = _date_period(measure.get("measure_start_date", measure.get("start_period")))
    end = _date_period(measure.get("measure_end_date", measure.get("end_period")))
    return (
        start is not None and end is not None
        and start <= period_number(year, "IV") and end >= period_number(year, "I")
    )


def period_profile(start, planned_end, actual_end, year, quarter):
    """Schedule state and delay evaluated at the explicitly selected report date."""
    report = period_number(year, quarter)
    start, planned_end, actual_end = map(_date_period, (start, planned_end, actual_end))
    if start is None or planned_end is None:
        return "", ""
    if actual_end is not None and actual_end <= report:
        return ST_DONE, "Без затримки" if actual_end <= planned_end else "Із затримкою"
    if report < start:
        return ST_NOTYET, ""
    if report > planned_end:
        return _OVERDUE, "Із затримкою"
    return "Виконується", "Без затримки"


def mio_year_status(unit, s1, s2, s3, year_fact, plan, ratio, *, start_year=None, report_year=None):
    """Annual monitoring status (М_заходи column O)."""
    if ratio == "в/а":
        return ST_OBSOLETE
    if report_year is not None:
        if start_year is None:
            return "Помилка: строк початку"
        if report_year < start_year:
            return ST_NOTYET
    if _int_is_num(ratio):
        return _numeric_status(ratio / 100)
    if ratio == "х":
        return "Немає фактичних даних" if not raw_value(year_fact) else "Неможливо оцінити"
    return ratio


def _submission_fact(record):
    if record is None:
        return ""
    numeric = record.get("numeric_value")
    return numeric if raw_value(numeric) else raw_value(record.get("value_text"))


_MIO_NAME_GUARD_EXCLUDED = {"count": 0}


def _approved_monitoring_index(monitoring_df, name_map=None):
    """
    Будує індекс погоджених подань: {(strat_code, year, quarter_key) → останній запис}.
    Останній — за submitted_at (як у Excel: остання погоджена відмітка періоду).

    П8 (захист від повторного використання коду): якщо у поданні збережено
    знімок назви заходу (object_name) і він НЕ відповідає поточній назві
    цього коду в Страт_матриці — подання зберігається в базі, але в оцінку
    НЕ враховується (оцінка — «відповідно до нинішніх», як узгоджено).
    Старі записи без object_name враховуються як раніше.
    """
    index = {}
    _MIO_NAME_GUARD_EXCLUDED["count"] = 0
    if monitoring_df is None or monitoring_df.empty:
        return index
    df = monitoring_df.copy()
    for col in ["approval_status", "strat_code", "year", "quarter",
                "status", "numeric_value", "submitted_at", "risks",
                "object_name", "object_kind", "indicator_name"]:
        if col not in df.columns:
            df[col] = ""
    df = df[df["approval_status"].astype(str).str.strip() == "Погоджено"].copy()
    if df.empty:
        return index
    df["_dt"] = pd.to_datetime(df["submitted_at"], errors="coerce", utc=True, format="mixed")
    df["_id"] = pd.to_numeric(df.get("id"), errors="coerce") if "id" in df else 0
    df = df.sort_values(["_dt", "_id"], na_position="first", kind="stable")
    for _, rec in df.iterrows():
        # Індекс ЗАХОДІВ: подання індикаторів сюди не потрапляють
        if raw_value(rec.get("object_kind")).lower() == "indicator":
            continue
        code = raw_value(rec.get("strat_code"))
        if name_map is not None:
            stored_name = raw_value(rec.get("object_name"))
            current_name = name_map.get(code)
            if stored_name and current_name is not None and not names_match(stored_name, current_name):
                _MIO_NAME_GUARD_EXCLUDED["count"] += 1
                continue
        key = (code, raw_value(rec.get("year")), quarter_key(rec.get("quarter")))
        index[key] = rec  # пізніший запис перезаписує ранній
    return index


def _approved_indicator_index(monitoring_df):
    """
    П7: окремий індекс подань ІНДИКАТОРІВ цілей/завдань:
    {(code, year, quarter) → {нормалізована назва показника → останній запис}}.
    Порожня назва (старі подання) зберігається під ключем "" (фолбек).
    """
    index = {}
    if monitoring_df is None or monitoring_df.empty:
        return index
    df = monitoring_df.copy()
    for col in ["approval_status", "strat_code", "year", "quarter",
                "numeric_value", "submitted_at", "object_kind", "indicator_name"]:
        if col not in df.columns:
            df[col] = ""
    df = df[df["approval_status"].astype(str).str.strip() == "Погоджено"].copy()
    if df.empty:
        return index
    df["_dt"] = pd.to_datetime(df["submitted_at"], errors="coerce", utc=True, format="mixed")
    df["_id"] = pd.to_numeric(df.get("id"), errors="coerce") if "id" in df else 0
    df = df.sort_values(["_dt", "_id"], na_position="first", kind="stable")
    for _, rec in df.iterrows():
        kind = raw_value(rec.get("object_kind")).lower()
        if kind and kind != "indicator":
            continue
        key = (
            raw_value(rec.get("strat_code")),
            raw_value(rec.get("year")),
            quarter_key(rec.get("quarter")),
        )
        ind_key = normalize_name(rec.get("indicator_name"))
        index.setdefault(key, {})[ind_key] = rec
    return index


def build_mio_measures_table(strat_df, monitoring_df, year):
    """
    Формує таблицю режиму «М_заходи» за один рік.

    Колонки (як в Excel «М_заходи»):
      Стратегічна ціль · Завдання · Захід · Індикатор · Од. виміру ·
      [I квартал: Факт, Стан] · [I півріччя: Факт, Стан] · [9 місяців: Факт, Стан] ·
      [РІК: Факт, Стан(формула)] · План · Співвідношення Факту і Плану, %(формула)

    Квартальні Факт/Стан підтягуються з погоджених подань моніторингу.
    Стан за РІК і Співвідношення обчислюються формулами Excel.
    """
    if strat_df is None or strat_df.empty or "object_type" not in strat_df.columns:
        return pd.DataFrame()
    year = int(year)
    measures = strat_df[strat_df["object_type"] == "measure"]
    mon_index = _approved_monitoring_index(
        monitoring_df, name_map=measure_name_by_code(strat_df))
    plan_col = f"target_{year}"

    rows = []
    for _, m in measures.iterrows():
        code = raw_value(m.get("code"))
        unit = raw_value(m.get("unit"))
        plan = m.get(plan_col, "")

        # Квартальні дані з моніторингу (Факт + нормалізований стан)
        period_fact = {}
        period_status = {}
        for label, qkey in MIO_PERIODS:
            rec = mon_index.get((code, str(year), qkey))
            if rec is not None:
                period_fact[label] = _submission_fact(rec)
                period_status[label] = normalize_period_status(rec.get("status"))
            else:
                period_fact[label] = ""
                period_status[label] = ""

        s1 = period_status["I квартал"]
        s2 = period_status["I півріччя"]
        s3 = period_status["9 місяців"]
        year_fact = period_fact["РІК"]

        # Формули Excel: спочатку співвідношення (Q8), потім стан за рік (O8)
        ratio = mio_fact_plan_ratio(unit, s1, s2, s3, year_fact, plan)
        start = m.get("measure_start_date", m.get("start_period"))
        end = m.get("measure_end_date", m.get("end_period"))
        actual_end = m.get("actual_completion_date")
        schedule_status, delay = period_profile(start, end, actual_end, year, "IV")
        start_year = _start_year(start)
        year_status = mio_year_status(
            unit, s1, s2, s3, year_fact, plan, ratio, start_year=start_year, report_year=year
        )

        rows.append({
            "Стратегічна ціль": (raw_value(m.get("parent_goal_code")) + " "
                                 + raw_value(m.get("parent_goal_name"))).strip(),
            "Завдання": (raw_value(m.get("parent_task_code")) + " "
                         + raw_value(m.get("parent_task_name"))).strip(),
            "Захід": code,
            "Назва заходу": raw_value(m.get("name")),
            "Індикатор": raw_value(m.get("indicator")),
            "Од. виміру": unit.replace("\n", " ").strip(),
            "ССП": raw_value(m.get("resp_main", m.get("department"))),
            "Початок заходу": raw_value(start),
            "Кінець заходу": raw_value(end),
            "Стан за строками": schedule_status,
            "Відхилення від строку": delay,
            "Рік початку": start_year,
            "Факт · I кв": period_fact["I квартал"],
            "Стан · I кв": s1,
            "Факт · I пів": period_fact["I півріччя"],
            "Стан · I пів": s2,
            "Факт · 9 міс": period_fact["9 місяців"],
            "Стан · 9 міс": s3,
            "Факт · РІК": year_fact,
            "Стан · РІК": year_status,
            "План (ціль. орієнтир)": raw_value(plan),
            "Факт/План, %": ratio,
        })

    return pd.DataFrame(rows)


def rv_period_score(status):
    """
    Бал за квартальний період (формули G8/H8/I8 аркуша «РВ (Заходи)»):

    =ЕСЛИ(М_заходи!I8=$AE$1;$AD$1;
       ЕСЛИ(М_заходи!I8=$AE$4;$AD$4;
          ЕСЛИ(М_заходи!I8=$AE$2;$AD$2;
             ЕСЛИ(М_заходи!I8=$AE$6;$AD$6;$AD$5))))

    `status` — нормалізований стан виконання періоду з «М_заходи».
    Повертає число (1.0 / 0.75 / 0.0) або рядок "х" / "в/а".
    """
    if status == ST_DONE:        # $AE$1
        return 1.0               # $AD$1
    if status == ST_NOTDONE:     # $AE$4
        return 0.0               # $AD$4
    if status == ST_PARTIAL:     # $AE$2
        return 0.75              # $AD$2
    if status == ST_OBSOLETE:    # $AE$6
        return "в/а"             # $AD$6
    return "х"



def rv_year_score(ratio):
    """Convert a numeric year result to 0–1, preserving nonnumeric output."""
    return min(100.0, ratio) / 100 if _int_is_num(ratio) else ratio


def rv_final_result(year_score, *, start_year=None, report_year=None):
    if year_score == "в/а":
        return ST_OBSOLETE
    if start_year is not None and report_year is not None and start_year > report_year:
        return ST_NOTYET
    return _numeric_status(year_score) if _int_is_num(year_score) else year_score


def build_rv_measures_table(strat_df, monitoring_df, year, *, measure_monitoring=None):
    """
    Формує таблицю режиму «РВ (Заходи)» за один рік.

    Бере стани з режиму «М_заходи» (G8…I8 ← I8/K8/M8, J8 ← Q8) і
    переводить їх у бали виконання (0–1) та кінцевий результат.

    Колонки (як в Excel «РВ (Заходи)», блок року):
      Захід · Бал I кв (G) · Бал I пів (H) · Бал 9 міс (I) ·
      Бал РІК (J) · Кінцевий результат (K)
    """
    base = measure_monitoring if measure_monitoring is not None else build_mio_measures_table(strat_df, monitoring_df, year)
    if base.empty:
        return base

    rows = []
    for _, r in base.iterrows():
        g_q1   = rv_period_score(r["Стан · I кв"])
        h_half = rv_period_score(r["Стан · I пів"])
        i_9m   = rv_period_score(r["Стан · 9 міс"])
        j_year = rv_year_score(r["Факт/План, %"])
        k_res  = rv_final_result(j_year, start_year=r["Рік початку"], report_year=int(year))

        rows.append({
            "Стратегічна ціль": r["Стратегічна ціль"],
            "Завдання":         r["Завдання"],
            "Захід":            r["Захід"],
            "Назва заходу":     r["Назва заходу"],
            "Індикатор":        r["Індикатор"],
            "Од. виміру":       r["Од. виміру"],
            "Бал · I кв":       g_q1,
            "Бал · I пів":      h_half,
            "Бал · 9 міс":      i_9m,
            "Бал · РІК":        j_year,
            "Кінцевий результат": k_res,
        })

    return pd.DataFrame(rows)


RV_PERIOD_COLS = ["Бал · I кв", "Бал · I пів", "Бал · 9 міс", "Бал · РІК"]


def rv_averageif(values):
    """СРЗНАЧЕСЛИ / AVERAGEIF над набором балів періоду.

    Усереднює лише числові бали (0–1), ігноруючи текстові «х»/«в/а».
    Якщо числових немає — повертає «х» (еквівалент ЕСЛИОШИБКА(…;"х")).
    """
    nums = [v for v in values if _int_is_num(v)]
    if not nums:
        return "х"
    return min(1.0, sum(nums) / len(nums))



def rv_goal_final_result(year_score, measure_statuses=()):
    if _int_is_num(year_score):
        return _numeric_status(year_score)
    states = set(measure_statuses)
    if states in ({ST_NOTYET}, {ST_OBSOLETE}):
        return next(iter(states))
    return _NO_YEAR


def build_rv_goals_table(strat_df, monitoring_df, year, *, measure_results=None):
    """Формує ієрархічну таблицю режиму «РВ (СЦ, Завдання)» за один рік.

    Дворівнева агрегація балів виконання з режиму «РВ (Заходи)»:
      • Завдання      = rv_averageif(балів ЗАХОДІВ із цим префіксом коду)
      • Стратег. ціль = rv_averageif(балів ЗАВДАНЬ із цим префіксом коду)

    Повертає DataFrame у порядку «ціль → її завдання» з колонками:
      Тип · Код · Назва · Бал · I кв · Бал · I пів · Бал · 9 міс ·
      Бал · РІК · Кінцевий результат · К-ть заходів · К-ть завдань
    """
    measures_df = measure_results if measure_results is not None else build_rv_measures_table(strat_df, monitoring_df, year)

    # 1) Бали ЗАХОДІВ: код заходу → [I кв, I пів, 9 міс, РІК]
    measure_scores, measure_statuses = {}, {}
    if not measures_df.empty:
        for _, m in measures_df.iterrows():
            mcode = raw_value(m["Захід"])
            if mcode:
                measure_scores[mcode] = [m[c] for c in RV_PERIOD_COLS]
                measure_statuses[mcode] = m["Кінцевий результат"]

    # 2) Довідники цілей і завдань з ієрархії Страт_матриці
    goals = strat_df[strat_df["object_type"] == "goal"][["code", "name"]]
    tasks = strat_df[strat_df["object_type"] == "task"][["code", "name"]]

    # 3) Бали ЗАВДАНЬ = AVERAGEIF за заходами (префікс коду завдання)
    task_scores, task_name, task_meas_cnt = {}, {}, {}
    for _, t in tasks.iterrows():
        tcode = raw_value(t["code"])
        if not tcode or tcode in task_scores:
            continue
        children = [sc for mc, sc in measure_scores.items() if mc.startswith(tcode)]
        task_scores[tcode] = [rv_averageif([c[i] for c in children]) for i in range(4)]
        task_name[tcode] = raw_value(t["name"])
        task_meas_cnt[tcode] = len(children)

    # 4) Бали ЦІЛЕЙ = AVERAGEIF за завданнями (префікс коду цілі)
    goal_scores, goal_name, goal_task_cnt, goal_meas_cnt = {}, {}, {}, {}
    for _, g in goals.iterrows():
        gcode = raw_value(g["code"])
        if not gcode or gcode in goal_scores:
            continue
        child_codes = [tc for tc in task_scores if tc.startswith(gcode)]
        children = [task_scores[tc] for tc in child_codes]
        goal_scores[gcode] = [rv_averageif([c[i] for c in children]) for i in range(4)]
        goal_name[gcode] = raw_value(g["name"])
        goal_task_cnt[gcode] = len(child_codes)
        goal_meas_cnt[gcode] = sum(task_meas_cnt.get(tc, 0) for tc in child_codes)

    # 5) Ієрархічне складання рядків: ціль, далі її завдання
    rows = []
    for gcode in sorted(goal_scores, key=code_sort_key):
        gp = goal_scores[gcode]
        rows.append({
            "Тип": "goal", "Код": gcode, "Назва": goal_name.get(gcode, ""),
            "Бал · I кв": gp[0], "Бал · I пів": gp[1],
            "Бал · 9 міс": gp[2], "Бал · РІК": gp[3],
            "Кінцевий результат": rv_goal_final_result(gp[3], [status for code, status in measure_statuses.items() if code.startswith(gcode)]),
            "К-ть заходів": goal_meas_cnt.get(gcode, 0),
            "К-ть завдань": goal_task_cnt.get(gcode, 0),
        })
        for tcode in sorted([tc for tc in task_scores if tc.startswith(gcode)], key=code_sort_key):
            tp = task_scores[tcode]
            rows.append({
                "Тип": "task", "Код": tcode, "Назва": task_name.get(tcode, ""),
                "Бал · I кв": tp[0], "Бал · I пів": tp[1],
                "Бал · 9 міс": tp[2], "Бал · РІК": tp[3],
                "Кінцевий результат": rv_goal_final_result(tp[3], [status for code, status in measure_statuses.items() if code.startswith(tcode)]),
                "К-ть заходів": task_meas_cnt.get(tcode, 0),
                "К-ть завдань": 0,
            })

    return pd.DataFrame(rows)


_MIO_GT_TARGET_YEAR = 2028



def mio_gt_progress_score(is_goal, unit, fact_year, year,
                          f2021, f2024, f2025, target_2028, indicator_name=""):
    """Score against the 2028 milestone, including the 2029 model column."""
    fact_text = raw_value(fact_year).casefold()
    target_text = raw_value(target_2028).casefold()
    if fact_text in {"", "н.д.", "н.д"} or target_text in {"", "н.д.", "н.д"}:
        return ""
    if is_yes_no_unit(unit):
        if fact_text in {"так", "ні"} and target_text in {"так", "ні"}:
            return 100.0 if fact_text == target_text else 0.0
        return "Помилка: очікується так/ні"

    fact, target = map(parse_number, (fact_year, target_2028))
    if fact is None or target is None:
        return "Помилка: очікується число"
    anchors = ((parse_number(f2025), 2025), (parse_number(f2024), 2024), (parse_number(f2021), 2021))
    base, base_year = next(((value, y) for value, y in anchors if value is not None), (None, None))
    unit_text = raw_value(unit).casefold()
    lower_better = unit_text.startswith("місце") or bool(re.search(
        r"неформальній зайнятості|не працює, не навчається", raw_value(indicator_name).casefold()
    ))
    if re.search(r"0\s*[-–—]\s*без змін", unit_text):
        if base is None:
            return ""
        return 100.0 if (fact <= base if lower_better else fact >= base) else 0.0
    if base is not None and target == base:
        return 100.0 if fact >= target else 0.0
    if target <= 0 or fact < 0 or (base is not None and base <= 0):
        return max(0.0, min(100.0, (fact - base) / (target - base) * 100)) if base is not None else ""
    if is_goal and base is not None:
        if (fact <= target if target < base else fact >= target):
            return 100.0
        fact_rate = (fact / base) ** (1 / (int(year) - base_year))
        target_rate = (target / base) ** (1 / (_MIO_GT_TARGET_YEAR - base_year))
        ratio = (2 - fact_rate) / (2 - target_rate) if target < base else fact_rate / target_rate
        return max(0.0, min(100.0, ratio * 100))
    if base is not None and target < base:
        return 100.0 if fact <= target else target / fact * 100
    return max(0.0, min(100.0, fact / target * 100))


def mio_gt_change(unit, fact_year, fact_prev):
    if is_yes_no_unit(unit):
        return ""
    fact, previous = map(parse_number, (fact_year, fact_prev))
    if fact is None or previous in (None, 0):
        return ""
    return fact / previous * 100


def _mio_indicator_year_fact(ind_index, code, year, indicator, *, allow_legacy):
    """Use the most recent approved value belonging to this exact indicator."""
    name = normalize_name(indicator)
    for quarter in ("IV", "III", "II", "I"):
        bucket = ind_index.get((code, str(year), quarter), {})
        record = bucket.get(name)
        if record is None and allow_legacy:
            record = bucket.get("")
        if record is not None:
            return raw_value(_submission_fact(record))
    return ""


_MIO_GT_YEARS = PLAN_YEARS


def build_mio_goals_tasks_table(strat_df, monitoring_df):
    """Формує таблицю режиму «МіО цілі/завдання».

    Один рядок = один показник цілі або завдання (як у «МіО_цілі_завдан»).
    Зберігає ієрархічний порядок «Страт_матриці»: ціль → її показники →
    її завдання → їх показники. Заходи (LEN коду ≥ 5) не входять.
    """
    if strat_df is None or strat_df.empty:
        return pd.DataFrame()

    ind_index = _approved_indicator_index(monitoring_df)
    goal_types = {"goal", "goal_indicator"}
    task_types = {"task", "task_indicator"}
    indicator_rows = strat_df[strat_df["object_type"].isin(goal_types | task_types)]
    if indicator_rows.empty or "indicator" not in indicator_rows.columns:
        return pd.DataFrame()
    indicator_names = indicator_rows["indicator"].map(normalize_name)
    distinct_indicators = indicator_names[indicator_names.ne("")].groupby(indicator_rows["code"].map(raw_value)).nunique()

    rows = []
    seen = set()
    for _, r in indicator_rows.iterrows():
        otype = raw_value(r.get("object_type"))
        indicator = raw_value(r.get("indicator"))
        if not indicator:                  # рядок без показника пропускаємо
            continue

        is_goal = otype in goal_types
        if is_goal:
            code = raw_value(r.get("parent_goal_code")) or raw_value(r.get("code"))
            owner = raw_value(r.get("parent_goal_name"))
        else:
            code = raw_value(r.get("parent_task_code")) or raw_value(r.get("code"))
            owner = raw_value(r.get("parent_task_name"))

        identity = (code, normalize_name(indicator))
        if identity in seen:
            continue
        seen.add(identity)
        unit = raw_value(r.get("unit")).replace("\n", " ").strip()
        f2021 = raw_value(r.get("base_2021"))
        f2024 = raw_value(r.get("fact_2024"))
        f2025 = raw_value(r.get("fact_2025"))
        target = raw_value(r.get("target_2028_end", r.get("strategic_target_2028")))

        entry = {
            "Рівень": "goal" if is_goal else "task",
            "Код": code,
            "Власник": owner,
            "Індикатор": indicator,
            "Од. виміру": unit,
            "Факт 2021": f2021,
            "Факт 2024": f2024,
            "Факт 2025": f2025,
            "Ціль 2028": target,
            "Ціль 2034": raw_value(r.get("target_2034", r.get("strategic_target_2034"))),
        }

        prev_fact = f2025                  # попередній для 2026 — факт 2025
        for y in _MIO_GT_YEARS:
            fact_y = _mio_indicator_year_fact(
                ind_index, code, y, indicator, allow_legacy=distinct_indicators.get(code, 0) == 1
            )
            entry[f"Факт {y}"] = fact_y
            entry[f"Зміна {y}"] = mio_gt_change(unit, fact_y, prev_fact)
            entry[f"Оцінка {y}"] = mio_gt_progress_score(
                is_goal, unit, fact_y, y, f2021, f2024, f2025, target, indicator
            )
            prev_fact = fact_y             # для наступного року попередній — цей факт

        fact_2028, target_num = map(parse_number, (entry["Факт 2028"], target))
        comparable = not is_yes_no_unit(unit) and fact_2028 is not None and target_num not in (None, 0)
        entry["Факт/ціль 2028, %"] = fact_2028 / target_num * 100 if comparable else ""
        entry["Відхилення 2028"] = fact_2028 - target_num if comparable else ""
        rows.append(entry)

    return pd.DataFrame(rows)


_INT_WEIGHTS = (0.20, 0.30, 0.50)


def _int_is_num(v):
    """Справжнє число (не None, не NaN). NaN з DataFrame має проходити як «порожньо»."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def numeric_percent(value):
    return float(value) if _int_is_num(value) else None



def _int_h_value(progress):
    """A numeric zero is a measured result and participates in averages."""
    return min(100.0, float(progress)) if _int_is_num(progress) else None


def _int_avg(values):
    """AVERAGEIF над H-величинами: лише числа; якщо жодного — None."""
    nums = [v for v in values if _int_is_num(v)]
    return sum(nums) / len(nums) if nums else None


def build_integral_table(strat_df, monitoring_df, *, indicators=None, hierarchy_results=None, years=PLAN_YEARS):
    """Будує дані режиму «Інт_Оцінка».

    Повертає (rows_df, goals_df):
      • rows_df — показникова таблиця (як «МіО_цілі_завдан») з прапорцями-якорями
        та поколонковими значеннями по роках: fact/h/i/j/k/int (None де комірка
        має бути порожньою — тобто не на рядку-якорі);
      • goals_df — зведення по цілях × роки (Інтеграл + компоненти I/J/K) для KPI,
        короткого підсумку й експорту.
    """
    mio = indicators if indicators is not None else build_mio_goals_tasks_table(strat_df, monitoring_df)
    if mio is None or mio.empty:
        return pd.DataFrame(), pd.DataFrame()

    # 1) Бал РІК виконання заходів по роках (з «РВ (СЦ, Завдання)») → {рік: {код: бал}}
    rv_score = {}
    for y in years:
        rvg = hierarchy_results[y] if hierarchy_results is not None else build_rv_goals_table(strat_df, monitoring_df, y)
        d = {}
        if rvg is not None and not rvg.empty:
            for _, rr in rvg.iterrows():
                d[raw_value(rr["Код"])] = rr["Бал · РІК"]
        rv_score[y] = d

    goal_rows = mio[mio["Рівень"] == "goal"]
    task_rows = mio[mio["Рівень"] == "task"]
    goal_codes = list(dict.fromkeys(goal_rows["Код"].map(raw_value)))
    task_codes = list(dict.fromkeys(task_rows["Код"].map(raw_value)))

    # 2) Поколонкові агрегати по роках
    goal_K, task_J = {}, {}          # K цілі (власні показники) · J завдання
    goal_I, task_I = {}, {}          # I заходів (бал РІК ×100)
    goal_Jcomp, goal_int = {}, {}    # середнє J завдань цілі · інтеграл
    wI, wJ, wK = _INT_WEIGHTS

    for y in years:
        gK, tJ, gI, tI, gJc, gInt = {}, {}, {}, {}, {}, {}

        for tcode in task_codes:
            vals = [_int_h_value(v) for v in
                    task_rows[task_rows["Код"].map(raw_value) == tcode][f"Оцінка {y}"]]
            tJ[tcode] = _int_avg(vals)
            bal = rv_score[y].get(tcode)
            tI[tcode] = bal * 100 if isinstance(bal, (int, float)) else None

        for gcode in goal_codes:
            vals = [_int_h_value(v) for v in
                    goal_rows[goal_rows["Код"].map(raw_value) == gcode][f"Оцінка {y}"]]
            gK[gcode] = _int_avg(vals)
            bal = rv_score[y].get(gcode)
            gI[gcode] = bal * 100 if isinstance(bal, (int, float)) else None
            # середнє J завдань цілі (префікс коду; лише числові J)
            jts = [tJ[tc] for tc in task_codes
                   if tc.startswith(gcode) and isinstance(tJ.get(tc), (int, float))]
            gJc[gcode] = sum(jts) / len(jts) if jts else None
            components = (gI[gcode], gJc[gcode], gK[gcode])
            gInt[gcode] = min(100.0, sum(w * value for w, value in zip((wI, wJ, wK), components))) if all(
                _int_is_num(value) for value in components
            ) else "х"

        goal_K[y], task_J[y] = gK, tJ
        goal_I[y], task_I[y] = gI, tI
        goal_Jcomp[y], goal_int[y] = gJc, gInt

    # 3) Показникові рядки + прапорці-якорі (перший рядок цілі / завдання)
    seen_goal, seen_task = set(), set()
    rows = []
    for _, r in mio.iterrows():
        is_goal = r["Рівень"] == "goal"
        code = raw_value(r["Код"])
        g_anchor = is_goal and code not in seen_goal
        t_anchor = (not is_goal) and code not in seen_task
        if g_anchor:
            seen_goal.add(code)
        if t_anchor:
            seen_task.add(code)

        entry = {
            "Рівень": r["Рівень"], "Код": code, "Власник": r["Власник"],
            "Індикатор": r["Індикатор"], "Од. виміру": r["Од. виміру"],
            "is_goal_anchor": g_anchor, "is_task_anchor": t_anchor,
        }
        for y in years:
            entry[f"fact_{y}"] = r[f"Факт {y}"]
            entry[f"h_{y}"] = r[f"Оцінка {y}"]            # відображаємо як прогрес, %
            # I — бал заходів цілі (на якорі цілі) або завдання (на якорі завдання)
            if g_anchor:
                entry[f"i_{y}"] = goal_I[y].get(code)
            elif t_anchor:
                entry[f"i_{y}"] = task_I[y].get(code)
            else:
                entry[f"i_{y}"] = None
            entry[f"j_{y}"] = task_J[y].get(code) if t_anchor else None
            entry[f"k_{y}"] = goal_K[y].get(code) if g_anchor else None
            entry[f"int_{y}"] = goal_int[y].get(code) if g_anchor else None
        rows.append(entry)
    rows_df = pd.DataFrame(rows)

    # 4) Зведення по цілях × роки
    gsum = []
    goal_name = {raw_value(r["Код"]): raw_value(r["Власник"])
                 for _, r in goal_rows.iterrows()}
    for gcode in goal_codes:
        rec = {"Код": gcode, "Ціль": goal_name.get(gcode, "")}
        for y in years:
            rec[f"Заходи {y}"] = goal_I[y].get(gcode)
            rec[f"Завдання {y}"] = goal_Jcomp[y].get(gcode)
            rec[f"Прогрес {y}"] = goal_K[y].get(gcode)
            rec[f"Інтеграл {y}"] = goal_int[y].get(gcode)
        gsum.append(rec)
    goals_df = pd.DataFrame(gsum)
    return rows_df, goals_df


FIN_SHEET_CANDIDATES = ["МіО Фінансування (Новий)", "МіО Фінансування", "Фінансування", "БП", "Sheet1", "Аркуш1"]


FIN_CODE_KEYS   = ["код заходу", "код", "захід", "strat_code", "measure_code", "code", "кпкв код"]


FIN_YEAR_KEYS   = ["рік", "year", "звітний рік"]


FIN_KPKVK_KEYS  = ["кпквк", "kpkvk", "kpkv", "код кпквк", "бюджетна програма"]


FIN_SOURCE_KEYS = ["інше джерело фінансування", "інше джерело", "джерело фінансування",
                   "other_source", "fin_source", "джерело"]


FIN_PLAN_KEYS   = ["план (млрд грн)", "план, млрд грн", "план млрд грн", "план млрд",
                   "план", "plan", "fin_plan", "fin_plan_bln"]


FIN_FACT_KEYS   = ["факт (млрд грн)", "факт, млрд грн", "факт млрд грн", "факт млрд",
                   "факт", "fact", "fin_fact", "fin_fact_bln"]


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


def _fin_lookup(fin_index, code, year):
    """Use only the requested year; an undated legacy file covers the 2026 report."""
    return fin_index.get((code, str(year))) or (fin_index.get((code, "")) if int(year) == PLAN_YEARS[0] else None) or {}


def build_financing_table(strat_df, monitoring_df, fin_index, year, *, measure_monitoring=None, measure_results=None):
    """
    Формує таблицю режиму «МіО Фінансування» за один рік.

    Колонки:
      Захід (якір: код+назва) · КПКВК · Інше джерело фінансування ·
      План, млрд грн · Факт, млрд грн · % виконання (фін.) ·
      Стан виконання заходу, % · Коефіцієнт еластичності.
    """
    base = measure_monitoring if measure_monitoring is not None else build_mio_measures_table(strat_df, monitoring_df, year)
    if base.empty:
        return base

    # Стан виконання заходу = «Бал · РІК» з «РВ (Заходи)» (модель: VLOOKUP,
    # стовпець 7/14/21 для 2026/2027/2028). Бал РІК — частка 0–1 / «х» / «в/а».
    rv = measure_results if measure_results is not None else build_rv_measures_table(
        strat_df, monitoring_df, year, measure_monitoring=base
    )
    rv_year_by_code = {}
    if not rv.empty:
        for _, rr in rv.iterrows():
            rv_year_by_code[rr["Захід"]] = rr["Бал · РІК"]

    # Плановий бюджет, КПКВК та інше джерело — зі Страт_матриці (дані app):
    #   Y=КПКВК · Z/AA/AB=план 2026/2027/2028 · AC=інше джерело.
    plan_col = f"fin_plan_{year}"
    strat_fin = {}
    for _, m in strat_df[strat_df["object_type"] == "measure"].iterrows():
        strat_fin[raw_value(m.get("code"))] = {
            "kpkvk": raw_value(m.get("kpkvk")),
            "other_source": raw_value(m.get("fin_other_source")),
            "plan_bln": parse_number(m.get(plan_col)) if plan_col in m else None,
        }

    rows = []
    for _, r in base.iterrows():
        code = r["Захід"]
        sfin = strat_fin.get(code, {})
        fin = _fin_lookup(fin_index, code, year)   # окремий Excel (факт)

        kpkvk     = sfin.get("kpkvk", "") or fin.get("kpkvk", "")
        other_src = sfin.get("other_source", "") or fin.get("other_source", "")
        # План — пріоритетно зі Страт_матриці; якщо немає, з окремого Excel.
        plan_bln  = sfin.get("plan_bln", None)
        if plan_bln is None:
            plan_bln = fin.get("plan_bln", None)
        # Факт — з окремого Excel «БП під моніторинг СП».
        fact_bln  = fin.get("fact_bln", None)

        # ── Показуємо ЛИШЕ заходи, що мають фінансування ──
        # за держбюджетом (КПКВК або плановий обсяг) АБО за іншим джерелом.
        has_state_budget = bool(kpkvk) or (plan_bln is not None)
        has_other_source = bool(other_src)
        if not (has_state_budget or has_other_source or fact_bln is not None):
            continue  # фінансування немає — захід не відображається

        # % виконання (фін.) = Факт / План (модель: H = G/F). У відсотках (×100).
        if plan_bln is not None and plan_bln > 0 and fact_bln is not None:
            fin_pct = fact_bln / plan_bln * 100.0
        else:
            fin_pct = None

        # Стан виконання заходу, % = Бал РІК заходу × 100 (частка 0–1 → %).
        rv_year = rv_year_by_code.get(code, "х")
        if _int_is_num(rv_year):
            state_pct = rv_year * 100.0
        else:
            state_pct = rv_year  # "х" / "в/а"

        # К еластичності = % виконання / стан виконання (модель: J = H/I).
        # IFERROR(IF(H/I; H/I; ""): порожньо при нульовому факті/стані або помилці.
        if (fin_pct not in (None, 0, 0.0)
                and isinstance(state_pct, (int, float)) and state_pct not in (0, 0.0)):
            elasticity = fin_pct / state_pct
        else:
            elasticity = None

        rows.append({
            "Стратегічна ціль": r["Стратегічна ціль"],
            "Завдання":         r["Завдання"],
            "Захід":            code,
            "Назва заходу":     r["Назва заходу"],
            "Індикатор":        r["Індикатор"],
            "Од. виміру":       r["Од. виміру"],
            "КПКВК":            kpkvk,
            "Інше джерело фінансування": other_src,
            "План, млрд грн":   plan_bln,
            "Факт, млрд грн":   fact_bln,
            "% виконання":      fin_pct,
            "Стан виконання заходу, %": state_pct,
            "Коефіцієнт еластичності":  elasticity,
        })

    return pd.DataFrame(rows)

def summarize_financing(frame):
    """Keep missing facts distinct and compare plan/fact only on matched rows."""
    if frame.empty:
        return None, None, None
    plan = pd.to_numeric(frame["План, млрд грн"], errors="coerce")
    fact = pd.to_numeric(frame["Факт, млрд грн"], errors="coerce")
    comparable = plan.gt(0) & fact.notna()
    return (
        float(plan.sum()) if plan.notna().any() else None,
        float(fact.sum()) if fact.notna().any() else None,
        float(fact[comparable].sum() / plan[comparable].sum() * 100) if comparable.any() else None,
    )


def load_financing_index(path: str | Path = "БП під моніторинг СП.xlsx") -> dict:
    """Pure reusable loader for the financing source used by MіO and Analytics."""
    index: dict = {}
    try:
        xls = pd.ExcelFile(path, engine="openpyxl")
    except Exception:
        return index
    sheet = next((s for s in FIN_SHEET_CANDIDATES if s in xls.sheet_names), xls.sheet_names[0] if xls.sheet_names else None)
    if sheet is None:
        return index
    try:
        with xls:
            if sheet == "МіО Фінансування (Новий)":
                layout = xls.parse(sheet, header=None)
                offsets = {year: 5 + 6 * position for position, year in enumerate(PLAN_YEARS)}
                if len(layout) > 3 and all(
                    offset + 1 < layout.shape[1]
                    and parse_number(layout.iloc[1, offset]) == year
                    and "факт" in raw_value(layout.iloc[2, offset + 1]).casefold()
                    for year, offset in offsets.items()
                ):
                    for row in layout.iloc[4:].itertuples(index=False, name=None):
                        code = raw_value(row[2])
                        if not re.fullmatch(r"\d+\.\d+\.\d+\.?", code):
                            continue
                        for year, offset in offsets.items():
                            index[(code, str(year))] = {
                                "kpkvk": raw_value(row[4]),
                                "plan_bln": parse_number(row[offset]),
                                "fact_bln": parse_number(row[offset + 1]),
                            }
                    return index
            df = xls.parse(sheet)
    except Exception:
        return index
    if df is None or df.empty:
        return index
    cols = list(df.columns)
    k_code = _fin_match_col(cols, FIN_CODE_KEYS)
    k_year = _fin_match_col(cols, FIN_YEAR_KEYS)
    k_kpkvk = _fin_match_col(cols, FIN_KPKVK_KEYS)
    k_src = _fin_match_col(cols, FIN_SOURCE_KEYS)
    if not k_code:
        return index
    plan_by_year, fact_by_year = _fin_year_columns(cols)
    wide = (not k_year) and (plan_by_year or fact_by_year)
    if wide:
        for _, rec in df.iterrows():
            code = raw_value(rec.get(k_code))
            if not code:
                continue
            kpkvk = raw_value(rec.get(k_kpkvk)) if k_kpkvk else ""
            src = raw_value(rec.get(k_src)) if k_src else ""
            for yr in set(plan_by_year) | set(fact_by_year):
                plan = parse_number(rec.get(plan_by_year[yr])) if yr in plan_by_year else None
                fact = parse_number(rec.get(fact_by_year[yr])) if yr in fact_by_year else None
                index[(code, yr)] = {"kpkvk": kpkvk, "other_source": src, "plan_bln": plan, "fact_bln": fact}
    else:
        k_plan = _fin_match_col(cols, FIN_PLAN_KEYS)
        k_fact = _fin_match_col(cols, FIN_FACT_KEYS)
        for _, rec in df.iterrows():
            code = raw_value(rec.get(k_code))
            if not code:
                continue
            year = raw_value(rec.get(k_year)) if k_year else ""
            ym = re.search(r"(20\d{2})", year)
            year = ym.group(1) if ym else year
            index[(code, year)] = {
                "kpkvk": raw_value(rec.get(k_kpkvk)) if k_kpkvk else "",
                "other_source": raw_value(rec.get(k_src)) if k_src else "",
                "plan_bln": parse_number(rec.get(k_plan)) if k_plan else None,
                "fact_bln": parse_number(rec.get(k_fact)) if k_fact else None,
            }
    return index


def build_mio_analytics(
    strat_df: pd.DataFrame,
    monitoring_df: pd.DataFrame,
    years: list[int] | tuple[int, ...],
    financing_path: str | Path = "БП під моніторинг СП.xlsx",
) -> dict[str, pd.DataFrame]:
    """Calculate each requested annual stage once for analytical consumers."""
    years = sorted({int(year) for year in years if int(year) in PLAN_YEARS}) or [PLAN_YEARS[0]]
    indicators = build_mio_goals_tasks_table(strat_df, monitoring_df)
    financing_index = load_financing_index(financing_path)
    hierarchy_results, monitor_parts, financing_parts = {}, [], []
    for year in years:
        monitored = build_mio_measures_table(strat_df, monitoring_df, year)
        results = build_rv_measures_table(strat_df, monitoring_df, year, measure_monitoring=monitored)
        hierarchy_results[year] = build_rv_goals_table(strat_df, monitoring_df, year, measure_results=results)
        financed = build_financing_table(
            strat_df, monitoring_df, financing_index, year, measure_monitoring=monitored, measure_results=results
        )
        if not monitored.empty:
            monitor_parts.append(monitored.assign(Рік=year))
        if not financed.empty:
            financing_parts.append(financed.assign(Рік=year))
    rows, goals = build_integral_table(
        strat_df, monitoring_df, indicators=indicators, hierarchy_results=hierarchy_results, years=years
    )
    return {
        "integral_rows": rows,
        "goals": goals,
        "goals_tasks": indicators,
        "measures": pd.concat(monitor_parts, ignore_index=True) if monitor_parts else pd.DataFrame(),
        "financing": pd.concat(financing_parts, ignore_index=True) if financing_parts else pd.DataFrame(),
    }
