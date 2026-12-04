"""Архівні знімки ДЕМО 2.0: побудова, стиснення, читання та експорти."""

from __future__ import annotations

import base64
import gzip
import io
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from core.db import fetch_all
from core.strategic_data import load_strat_matrix
from core.config import PLAN_YEARS
from core.periods import quarter_key
from core.closeouts import append_confirmed_closeout_facts, expand_confirmed_closeout_records
from core import mio_shared
from core.dashboard_metrics import build_period_kpi_snapshot, DASHBOARD_FORMULA_VERSION

KYIV_TZ = ZoneInfo("Europe/Kyiv")
ARCHIVE_SCHEMA_VERSION = "DEMO2-ARCHIVE-2"




QUARTER_MAP = {
    1: "I",
    2: "II",
    3: "III",
    4: "IV",
    "1": "I",
    "2": "II",
    "3": "III",
    "4": "IV",
    "I": "I",
    "II": "II",
    "III": "III",
    "IV": "IV",
}


def _clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    return str(value).strip()


def _json_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if hasattr(value, "item"):
        try:
            return value.item()
        except (ValueError, TypeError):
            pass
    if isinstance(value, float) and pd.isna(value):
        return None
    if not isinstance(value, (list, dict, tuple, set)):
        try:
            if pd.isna(value):
                return None
        except (TypeError, ValueError):
            pass
    return value


def _records(frame: pd.DataFrame | None) -> list[dict[str, Any]]:
    if frame is None or frame.empty:
        return []
    rows: list[dict[str, Any]] = []
    for raw in frame.to_dict(orient="records"):
        rows.append({str(key): _json_value(value) for key, value in raw.items()})
    return rows


def _safe_fetch(client: Any, table: str, select: str = "*") -> list[dict[str, Any]]:
    try:
        return fetch_all(table, select, order=("id", False), client=client)
    except Exception:
        # Не всі історичні інсталяції мають допоміжні таблиці.
        return []


def _quarter_key(value: Any) -> str:
    raw = _clean(value).upper()
    return QUARTER_MAP.get(value, QUARTER_MAP.get(raw, raw))





def build_main_snapshot(
    strat_df: pd.DataFrame,
    requests: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Повна таблиця Головної: структура плюс всі накопичені звітні періоди."""
    if strat_df is None or strat_df.empty:
        return []

    frame = strat_df.copy()
    if "code" not in frame.columns:
        return _records(frame)

    periods: set[tuple[int, str]] = set()
    latest: dict[tuple[str, int, str], dict[str, Any]] = {}
    ordered_requests = sorted(
        requests,
        key=lambda row: (_clean(row.get("submitted_at")), int(row.get("id") or 0)),
    )
    for row in ordered_requests:
        code = _clean(row.get("strat_code"))
        try:
            year = int(row.get("year"))
        except (TypeError, ValueError):
            continue
        quarter = _quarter_key(row.get("quarter"))
        if not code or quarter not in {"I", "II", "III", "IV"}:
            continue
        periods.add((year, quarter))
        latest[(code, year, quarter)] = row

    quarter_order = {"I": 1, "II": 2, "III": 3, "IV": 4}
    for year, quarter in sorted(periods, key=lambda item: (item[0], quarter_order[item[1]])):
        status_col = f"{year} {quarter} кв. · Статус виконання"
        fact_col = f"{year} {quarter} кв. · Фактичне значення"
        approval_col = f"{year} {quarter} кв. · Статус погодження"
        progress_col = f"{year} {quarter} кв. · Опис прогресу"
        risk_col = f"{year} {quarter} кв. · Ризики"

        def request_for_code(code_value: Any) -> dict[str, Any]:
            return latest.get((_clean(code_value), year, quarter), {})

        rows = frame["code"].map(request_for_code)
        frame[status_col] = rows.map(lambda row: _clean(row.get("status")))
        frame[fact_col] = rows.map(
            lambda row: _json_value(
                row.get("numeric_value")
                if row.get("numeric_value") not in (None, "")
                else row.get("value_text")
            )
        )
        frame[approval_col] = rows.map(lambda row: _clean(row.get("approval_status")))
        frame[progress_col] = rows.map(lambda row: _clean(row.get("progress_text")))
        frame[risk_col] = rows.map(lambda row: _clean(row.get("risks")))

    return _records(frame)


def build_mio_snapshot(
    strat_df: pd.DataFrame,
    requests: list[dict[str, Any]],
    *,
    closeouts: list[dict[str, Any]] | None = None,
    period_locks: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Capture the same annual measure results used by MіO and Analytics."""
    if strat_df is None or strat_df.empty or "object_type" not in strat_df.columns:
        return [], []

    closeout_records = expand_confirmed_closeout_records(closeouts, requests)
    monitoring_df = append_confirmed_closeout_facts(pd.DataFrame(requests), closeout_records, include_incomplete=False)
    locked = {
        (str(row.get("year")), quarter_key(row.get("quarter")))
        for row in (period_locks or []) if row.get("locked") is True
    }
    if locked and not monitoring_df.empty:
        is_locked = monitoring_df.apply(
            lambda row: (str(row.get("year")), quarter_key(row.get("quarter"))) in locked, axis=1
        )
        monitoring_df = monitoring_df.loc[~is_locked]
    annual_frames = []
    for year in PLAN_YEARS:
        monitored = mio_shared.build_mio_measures_table(strat_df, monitoring_df, year)
        if monitored.empty:
            continue
        results = mio_shared.build_rv_measures_table(
            strat_df, monitoring_df, year, measure_monitoring=monitored
        )
        data = monitored.rename(columns={"Захід": "Код заходу", "Од. виміру": "Одиниця виміру"})
        data.insert(0, "Рік", year)
        data["Річний бал виконання"] = pd.to_numeric(results["Бал · РІК"], errors="coerce") * 100
        data["Кінцевий результат"] = results["Кінцевий результат"]
        annual_frames.append(data.drop(columns=["Рік початку"]))

    if not annual_frames:
        return [], []
    detail_df = pd.concat(annual_frames, ignore_index=True)
    detail = _records(detail_df)
    summary_rows: list[dict[str, Any]] = []
    for (year, department), group in detail_df.groupby(["Рік", "ССП"], dropna=False):
        scores = pd.to_numeric(group["Річний бал виконання"], errors="coerce").dropna()
        numeric_ratios = pd.to_numeric(group["Факт/План, %"], errors="coerce").dropna()
        status_counts = group["Стан · РІК"].value_counts().to_dict()
        summary_rows.append({
            "Рік": int(year),
            "ССП": _clean(department),
            "Кількість заходів": int(len(group)),
            "Заходів з оцінюваним річним статусом": int(scores.count()),
            "Середній річний бал виконання": round(float(scores.mean()), 2) if not scores.empty else None,
            "Середнє Факт/План, %": round(float(numeric_ratios.mean()), 2) if not numeric_ratios.empty else None,
            "Виконано": int(status_counts.get("Виконано", 0)),
            "Частково виконано": int(status_counts.get("Частково виконано", 0)),
            "Не виконано": int(status_counts.get("Не виконано", 0)),
            "Не настав час": int(status_counts.get("Не настав час", 0)),
            "Втратило актуальність": int(status_counts.get("Втратило актуальність", 0)),
            "Немає фактичних даних": int(status_counts.get("Немає фактичних даних", 0)),
            "Неможливо оцінити": int(status_counts.get("Неможливо оцінити", 0)),
        })
    return detail, summary_rows


def _coverage(requests: list[dict[str, Any]]) -> tuple[str, int | None, int | None]:
    periods: set[tuple[int, int]] = set()
    for row in requests:
        try:
            year = int(row.get("year"))
            quarter_raw = row.get("quarter")
            if isinstance(quarter_raw, int):
                quarter = quarter_raw
            else:
                q = _quarter_key(quarter_raw)
                quarter = {"I": 1, "II": 2, "III": 3, "IV": 4}.get(q)
            if quarter:
                periods.add((year, quarter))
        except (TypeError, ValueError):
            continue
    if not periods:
        return "Накопичені дані за всі доступні періоди", None, None
    ordered = sorted(periods)
    labels = [f"{QUARTER_MAP[q]} кв. {y}" for y, q in ordered]
    return ", ".join(labels), ordered[0][0], ordered[-1][0]


def build_archive_payload(client: Any, actor: dict[str, Any], reason: str) -> tuple[dict[str, Any], str]:
    """Будує повну фотографію системи та повертає metadata + gzip/base64 payload."""
    strat_df = load_strat_matrix().copy()
    requests = _safe_fetch(client, "monitoring_requests")
    versions = _safe_fetch(client, "monitoring_request_versions")
    logs = _safe_fetch(client, "monitoring_logs")
    closeouts = _safe_fetch(client, "closeout_requests")
    closeout_versions = _safe_fetch(client, "closeout_request_versions")
    period_locks = _safe_fetch(client, "period_locks")
    main_snapshot = build_main_snapshot(strat_df, requests)
    mio_detail, mio_summary = build_mio_snapshot(strat_df, requests, closeouts=closeouts, period_locks=period_locks)

    coverage_label, year_from, year_to = _coverage(requests)
    generated_at = datetime.now(timezone.utc)
    trend_kpi = None
    period_match = re.search(r"\b(I{1,3}|IV)\s+квартал\s+(20\d{2})\b", reason or "", flags=re.IGNORECASE)
    if period_match:
        trend_kpi = build_period_kpi_snapshot(
            strat_df,
            pd.DataFrame(requests),
            int(period_match.group(2)),
            period_match.group(1).upper(),
        )

    payload = {
        "schema_version": ARCHIVE_SCHEMA_VERSION,
        "generated_at_utc": generated_at.isoformat(),
        "generated_by": {
            "email": _clean(actor.get("email")),
            "name": _clean(actor.get("full_name") or actor.get("name")),
            "role": _clean(actor.get("role")),
        },
        "reason": reason,
        "coverage": coverage_label,
        "main_table": main_snapshot,
        "monitoring_requests": requests,
        "monitoring_request_versions": versions,
        "mio_components": mio_detail,
        "mio_ssp_summary": mio_summary,
        "monitoring_logs": logs,
        "closeout_requests": closeouts,
        "closeout_request_versions": closeout_versions,
        "period_locks": period_locks,
        "dashboard_trend_kpi": trend_kpi,
        "dashboard_formula_version": DASHBOARD_FORMULA_VERSION,
    }
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=_json_value).encode("utf-8")
    compressed = gzip.compress(raw, compresslevel=9)
    encoded = base64.b64encode(compressed).decode("ascii")

    measure_count = 0
    if not strat_df.empty and "object_type" in strat_df.columns:
        measure_count = int((strat_df["object_type"] == "measure").sum())

    metadata = {
        "schema_version": ARCHIVE_SCHEMA_VERSION,
        "generated_at_utc": generated_at.isoformat(),
        "coverage_label": coverage_label,
        "coverage_year_from": year_from,
        "coverage_year_to": year_to,
        "structure_row_count": len(main_snapshot),
        "request_count": len(requests),
        "version_count": len(versions),
        "measure_count": measure_count,
        "mio_record_count": len(mio_detail),
        "log_count": len(logs),
        "closeout_count": len(closeouts),
        "closeout_version_count": len(closeout_versions),
        "payload_size_bytes": len(compressed),
        "anchor_year": generated_at.astimezone(KYIV_TZ).year,
        "anchor_quarter": ((generated_at.astimezone(KYIV_TZ).month - 1) // 3) + 1,
    }
    return metadata, encoded


def create_archive_snapshot(
    client: Any,
    *,
    actor: dict[str, Any],
    reason: str,
    snapshot_type: str,
    replaces_snapshot_id: int | None = None,
    replacement_reason: str = "",
) -> dict[str, Any]:
    reason = _clean(reason)
    if not reason:
        raise ValueError("Причина створення архівного знімка є обов’язковою.")
    if replaces_snapshot_id is not None and not _clean(replacement_reason):
        raise ValueError("Для знімка-заміни обов’язково зазначте причину заміни.")

    metadata, encoded = build_archive_payload(client, actor, reason)
    meta = {
        **metadata,
        "reason": reason,
        "snapshot_type": snapshot_type,
        "replaces_snapshot_id": replaces_snapshot_id,
        "replacement_reason": _clean(replacement_reason),
    }
    response = client.rpc(
        "transition_create_archive_snapshot",
        {
            "p_snapshot_meta": meta,
            "p_snapshot_gzip_b64": encoded,
            "p_actor": {
                "email": _clean(actor.get("email")),
                "name": _clean(actor.get("full_name") or actor.get("name")),
                "role": _clean(actor.get("role")),
            },
        },
    ).execute()
    result = response.data
    if isinstance(result, list) and len(result) == 1 and isinstance(result[0], dict):
        result = result[0]
    return result if isinstance(result, dict) else {"success": False, "message": "Некоректна відповідь сервера."}


def decode_snapshot_payload(value: str | None) -> dict[str, Any]:
    if not value:
        return {}
    raw = gzip.decompress(base64.b64decode(value.encode("ascii")))
    return json.loads(raw.decode("utf-8"))


def format_kyiv(value: Any) -> str:
    if not value:
        return "—"
    ts = pd.to_datetime(value, errors="coerce", utc=True)
    if pd.isna(ts):
        return _clean(value) or "—"
    return ts.to_pydatetime().astimezone(KYIV_TZ).strftime("%d.%m.%Y %H:%M")


def snapshot_marker(snapshot: dict[str, Any]) -> str:
    return f"Сформовано з архівного знімка від {format_kyiv(snapshot.get('archived_at'))}"


def _frame(payload: dict[str, Any], key: str) -> pd.DataFrame:
    value = payload.get(key, [])
    return pd.DataFrame(value if isinstance(value, list) else [])


def export_snapshot_excel(snapshot: dict[str, Any], payload: dict[str, Any]) -> bytes:
    output = io.BytesIO()
    marker = snapshot_marker(snapshot)
    with pd.ExcelWriter(output, engine="xlsxwriter") as writer:
        title = pd.DataFrame([
            ["Архівний знімок", format_kyiv(snapshot.get("archived_at"))],
            ["Позначка", marker],
            ["Хто створив", _clean(snapshot.get("archived_by"))],
            ["Тип", "Автоматичний" if snapshot.get("snapshot_type") == "automatic" else "Ручний"],
            ["Охоплені періоди", _clean(snapshot.get("coverage_label"))],
            ["Причина", _clean(snapshot.get("reason"))],
            ["Причина заміни", _clean(snapshot.get("replacement_reason"))],
        ], columns=["Поле", "Значення"])
        title.to_excel(writer, sheet_name="Титулка", index=False)
        sheets = [
            ("Головна", "main_table"),
            ("Заявки", "monitoring_requests"),
            ("Версії", "monitoring_request_versions"),
            ("МіО_складові", "mio_components"),
            ("МіО_ССП", "mio_ssp_summary"),
            ("Журнал", "monitoring_logs"),
            ("Ручні_закриття", "closeout_requests"),
        ]
        for sheet_name, key in sheets:
            frame = _frame(payload, key)
            pd.DataFrame([[marker]]).to_excel(
                writer, sheet_name=sheet_name, index=False, header=False, startrow=0
            )
            frame.to_excel(writer, sheet_name=sheet_name, index=False, startrow=2)
            worksheet = writer.sheets[sheet_name]
            worksheet.freeze_panes(2, 0)
            worksheet.autofilter(2, 0, max(2, len(frame) + 2), max(0, len(frame.columns) - 1))
    return output.getvalue()


def export_snapshot_docx(snapshot: dict[str, Any], payload: dict[str, Any]) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading("Архівний знімок системи моніторингу", 0)
    doc.add_paragraph(snapshot_marker(snapshot))
    doc.add_paragraph(f"Створено: {format_kyiv(snapshot.get('archived_at'))}")
    doc.add_paragraph(f"Автор: {_clean(snapshot.get('archived_by'))}")
    doc.add_paragraph(f"Охоплені періоди: {_clean(snapshot.get('coverage_label'))}")
    doc.add_paragraph(f"Причина: {_clean(snapshot.get('reason'))}")
    if _clean(snapshot.get("replacement_reason")):
        doc.add_paragraph(f"Причина заміни: {_clean(snapshot.get('replacement_reason'))}")

    sections = [
        ("Заявки", "monitoring_requests", ["id", "strat_code", "year", "quarter", "department", "status", "approval_status"]),
        ("Оцінки МіО", "mio_ssp_summary", None),
        ("Журнал дій", "monitoring_logs", ["changed_at", "request_id", "action", "old_status", "new_status", "changed_by"]),
    ]
    for title, key, preferred in sections:
        doc.add_heading(title, level=1)
        frame = _frame(payload, key)
        if frame.empty:
            doc.add_paragraph("Немає даних.")
            continue
        columns = [col for col in (preferred or list(frame.columns)) if col in frame.columns]
        if not columns:
            columns = list(frame.columns)
        table = doc.add_table(rows=1, cols=len(columns))
        table.style = "Table Grid"
        for idx, col in enumerate(columns):
            table.rows[0].cells[idx].text = str(col)
        for _, row in frame.iterrows():
            cells = table.add_row().cells
            for idx, col in enumerate(columns):
                cells[idx].text = _clean(row.get(col))
    output = io.BytesIO()
    doc.save(output)
    return output.getvalue()


def export_snapshot_pdf(snapshot: dict[str, Any], payload: dict[str, Any]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer

    output = io.BytesIO()
    try:
        pdfmetrics.registerFont(TTFont("DejaVuSans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
        font = "DejaVuSans"
    except Exception:
        font = "Helvetica"

    styles = getSampleStyleSheet()
    for style in styles.byName.values():
        style.fontName = font
    doc = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=14 * mm,
        leftMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    story = [
        Paragraph("Архівний знімок системи моніторингу", styles["Title"]),
        Paragraph(snapshot_marker(snapshot), styles["Heading2"]),
        Spacer(1, 6),
        Paragraph(f"Автор: {_clean(snapshot.get('archived_by'))}", styles["BodyText"]),
        Paragraph(f"Охоплені періоди: {_clean(snapshot.get('coverage_label'))}", styles["BodyText"]),
        Paragraph(f"Причина: {_clean(snapshot.get('reason'))}", styles["BodyText"]),
    ]
    if _clean(snapshot.get("replacement_reason")):
        story.append(Paragraph(f"Причина заміни: {_clean(snapshot.get('replacement_reason'))}", styles["BodyText"]))

    sections = [
        ("Заявки", "monitoring_requests", ["id", "strat_code", "year", "quarter", "department", "status", "approval_status"]),
        ("Оцінки МіО по ССП", "mio_ssp_summary", None),
        ("Журнал дій", "monitoring_logs", ["changed_at", "request_id", "action", "old_status", "new_status", "changed_by"]),
    ]
    for title, key, preferred in sections:
        story.extend([PageBreak(), Paragraph(title, styles["Heading1"]), Paragraph(snapshot_marker(snapshot), styles["BodyText"])])
        frame = _frame(payload, key)
        if frame.empty:
            story.append(Paragraph("Немає даних.", styles["BodyText"]))
            continue
        columns = [col for col in (preferred or list(frame.columns)) if col in frame.columns]
        if not columns:
            columns = list(frame.columns)
        for _, row in frame.iterrows():
            text = " · ".join(f"{col}: {_clean(row.get(col))}" for col in columns)
            story.append(Paragraph(text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"), styles["BodyText"]))
            story.append(Spacer(1, 3))
    doc.build(story)
    return output.getvalue()
