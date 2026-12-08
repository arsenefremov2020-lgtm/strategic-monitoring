import re
import html
import math
import io
from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from core.period_locks import exclude_locked_periods
from core.timeutils import now_kyiv
from core.page_setup import page_setup, render_footer
from core.config import PLAN_YEARS
from core.deputies import deputy_options
from core.strategic_data import plan_for_deputies
from core.strategic_data import load_strat_matrix as core_load_strat_matrix
from core import monitoring_data
from core.ui import load_css, render_readonly_table
from core import operational
from core.mio_shared import (
    RV_PERIOD_COLS,
    ST_DONE,
    ST_NOTDONE,
    ST_NOTYET,
    ST_OBSOLETE,
    ST_PARTIAL,
    _MIO_NAME_GUARD_EXCLUDED,
    _int_h_value,
    _int_is_num,
    numeric_percent,
    build_financing_table,
    build_integral_table,
    build_mio_goals_tasks_table,
    build_mio_measures_table,
    build_rv_goals_table,
    build_rv_measures_table,
    code_sort_key,
    load_financing_index,
    measure_planned_in_year,
    parse_number,
    raw_value,
    summarize_financing,
)
from core.closeouts import append_confirmed_closeout_facts
from core.exports import fig_png_bytes, render_png_download, write_styled_excel, build_legacy_presentation_pdf
from core.errors import log_cosmetic_error, show_warning
from core.access import filter_actions_for_user, filter_requests_for_user

current_user = page_setup("Оцінка МіО", page_name="Оцінка МіО")





# ============================================================
# STYLE
# ============================================================

st.markdown("""
<style>
header[data-testid="stHeader"] {
    background: transparent !important;
}
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', 'Helvetica Neue', 'Arial', sans-serif;
}

.stApp {
    background: #F7F9FC;
}
.main .block-container {
    max-width: min(1500px, 98vw);
    padding: clamp(0.5rem, 2vw, 1.5rem) clamp(0.5rem, 2vw, 2rem);
    position: relative;
    z-index: 1;
}

/* ── UA stripe ── */
.ua-stripe {
    height: 5px;
    border-radius: 0 0 6px 6px;
    background: linear-gradient(90deg, #005BBB 50%, #FFD500 50%);
    margin-bottom: 16px;
    box-shadow: 0 2px 8px rgba(0,91,187,0.15);
}

/* ── Ministry label ── */
.ministry-label {
    text-align: right;
    color: #61708A;
    font-size: clamp(11px, 1.1vw, 14px);
    font-weight: 700;
    margin-bottom: 10px;
    letter-spacing: 0.01em;
}

/* ── Header card ── */
.header-card {
    background: #F7F9FC;
    border: 1px solid #DCE4F0;
    border-left: 5px solid #005BBB;
    border-radius: 12px;
    padding: clamp(16px, 2.2vw, 24px) clamp(16px, 2.5vw, 32px);
    margin-bottom: 20px;
    box-shadow: 0 4px 20px rgba(0,91,187,0.08), 0 1px 4px rgba(0,0,0,0.04);
    display: block;
}

.header-main { width: 100%; min-width: 200px; }

.header-title {
    font-size: clamp(20px, 2.5vw, 30px);
    font-weight: 900;
    color: #032A63;
    margin: 0 0 6px 0;
    line-height: 1.2;
}

.header-subtitle {
    font-size: clamp(12px, 1.1vw, 14px);
    color: #61708A;
    line-height: 1.55;
    max-width: none;
    width: 100%;
}

.header-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: flex-start;
    padding-top: 14px;
}

.pill {
    background: #EAF1FF;
    border: 1px solid #BFD3F2;
    border-radius: 20px;
    padding: 5px 12px;
    font-size: clamp(10px, 0.9vw, 12px);
    color: #032A63;
    font-weight: 600;
    white-space: nowrap;
}

/* ── Section card ── */
.section-card {
    background: #ffffff;
    border: 1px solid #DCE4F0;
    border-radius: 12px;
    padding: clamp(14px, 2vw, 22px) clamp(14px, 2vw, 24px);
    margin-bottom: 18px;
    box-shadow: 0 2px 12px rgba(0,0,0,0.04);
}

div[data-testid="stMarkdownContainer"] .section-card:empty {
    display: none !important;
}

.section-title {
    font-size: clamp(14px, 1.3vw, 17px);
    font-weight: 800;
    color: #032A63;
    margin: 0 0 14px 0;
}

.section-subtitle {
    font-size: clamp(11px, 0.95vw, 13px);
    color: #61708A;
    margin: 0 0 12px 0;
}

/* ── Блок формул режиму («реальна» + «спрощена») ── */
.formula-box {
    background: #F7F9FC;
    border: 1px solid #DCE4F0;
    border-left: 4px solid #032A63;
    border-radius: 10px;
    padding: 14px 16px;
    margin-bottom: 14px;
}
.formula-box .fb-title {
    font-size: 12px;
    font-weight: 900;
    text-transform: uppercase;
    letter-spacing: .04em;
    color: #032A63;
    margin-bottom: 10px;
}
.formula-row {
    display: grid;
    grid-template-columns: minmax(160px, 1fr) minmax(220px, 1.4fr) minmax(220px, 1.6fr);
    gap: 10px;
    padding: 8px 0;
    border-top: 1px solid #DCE4F0;
    align-items: start;
}
.formula-row:first-of-type {
    border-top: none;
}
.formula-row .f-label {
    font-size: 12px;
    font-weight: 800;
    color: #132238;
    padding-top: 2px;
}
.formula-row .f-real {
    font-family: "Courier New", monospace;
    font-size: 12.5px;
    font-weight: 700;
    color: #FF7A45;
    background: #FDF3D8;
    border: 1px solid #FDF3D8;
    border-radius: 6px;
    padding: 6px 8px;
    white-space: pre-wrap;
    line-height: 1.5;
}
.formula-row .f-simple {
    font-size: 12.5px;
    color: #61708A;
    line-height: 1.5;
    padding-top: 2px;
}
.formula-box .fb-note {
    font-size: 11.5px;
    color: #61708A;
    margin-top: 10px;
    line-height: 1.5;
}

/* ── Filter panel ── */
.filter-panel {
    background: #EAF1FF;
    border: 1px solid #BFD3F2;
    border-radius: 12px;
    padding: clamp(14px, 2vw, 20px) clamp(14px, 2vw, 22px);
    margin-bottom: 20px;
    box-shadow: 0 2px 10px rgba(0,91,187,0.06);
}

.filter-title {
    font-size: clamp(14px, 1.3vw, 17px);
    font-weight: 800;
    color: #032A63;
    margin-bottom: 12px;
}

/* ── Excel-style mode tabs (режими = вкладки) ── */
.mio-modebar {
    display: flex;
    gap: 4px;
    flex-wrap: wrap;
    padding: 8px 8px 0 8px;
    margin-bottom: 0;
    border-bottom: 2px solid #BFD3F2;
    background: #EAF1FF;
    border-radius: 12px 12px 0 0;
}
.mio-modebar-wrap {
    background: #ffffff;
    border: 1px solid #DCE4F0;
    border-radius: 12px;
    box-shadow: 0 2px 12px rgba(0,91,187,0.06);
    margin-bottom: 18px;
    overflow: hidden;
}
.mio-modebar-meta {
    padding: 10px 16px;
    font-size: 12px;
    color: #61708A;
    font-weight: 600;
}

/* Перетворюємо горизонтальний st.radio на вкладки Excel */
div[data-testid="stRadio"].mio-tabs > div { gap: 4px !important; }

/* ── Легенда станів ── */
.mio-legend {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 4px 0 14px 0;
}
.mio-chip {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    font-weight: 700;
    padding: 5px 12px;
    border-radius: 20px;
    border: 1px solid transparent;
}
.mio-chip .dot { width: 9px; height: 9px; border-radius: 50%; }
.mio-chip.done     { background:#E4F5EC; color:#0C713A; border-color:#1E9E57; }
.mio-chip.partial  { background:#FDF3D8; color:#8A6400; border-color:#F4B400; }
.mio-chip.notdone  { background:#FBE5E5; color:#DC4A4A; border-color:#DC4A4A; }
.mio-chip.notyet   { background:#DCE4F0; color:#61708A; border-color:#DCE4F0; }
.mio-chip.obsolete { background:#ede9fe; color:#5b21b6; border-color:#ddd6fe; }
.mio-chip.done .dot     { background:#118847; }
.mio-chip.partial .dot  { background:#FF7A45; }
.mio-chip.notdone .dot  { background:#DC4A4A; }
.mio-chip.notyet .dot   { background:#8A96A8; }
.mio-chip.obsolete .dot { background:#7c3aed; }

/* ── Заглушка «у розробці» ── */
.mio-placeholder {
    text-align: center;
    padding: 48px 24px;
    border: 1.5px dashed #BFD3F2;
    border-radius: 14px;
    background: #EAF1FF;
    color: #61708A;
}
.mio-placeholder .big { font-size: 40px; margin-bottom: 8px; }
.mio-placeholder .ttl { font-size: 18px; font-weight: 800; color: #032A63; margin-bottom: 6px; }

/* ══════════════════════════════════════════════
   Красива таблиця режиму «М_заходи»
   ══════════════════════════════════════════════ */
.mio-tablewrap {
    max-height: 325px;
    overflow: auto;
    border: 1px solid #DCE4F0;
    border-radius: 10px;
    box-shadow: none;
    background: #ffffff;
    position: relative;
}
.mio-tablewrap::-webkit-scrollbar { height: 11px; width: 11px; }
.mio-tablewrap::-webkit-scrollbar-thumb {
    background: #DCE4F0; border-radius: 8px; border: 2px solid #ffffff;
}
.mio-tablewrap::-webkit-scrollbar-thumb:hover { background: #BFD3F2; }
.mio-tablewrap::-webkit-scrollbar-track { background: #F7F9FC; }

.mio-table {
    border-collapse: collapse;
    border-spacing: 0;
    width: 100%;
    table-layout: fixed;
    font-size: 13px;
    color: #132238;
    min-width: 1080px;
}

/* ── Заголовки ── */
.mio-table thead th {
    position: sticky;
    background: #EAF1FF;
    font-weight: 800;
    color: #032A63;
    text-align: center;
    padding: 9px 10px;
    border: 1px solid #DCE4F0;
    white-space: normal;
    overflow-wrap: anywhere;
    line-height: 1.22;
}
.mio-table thead tr.grp th { top: 0; z-index: 3; font-size: 12px; }
.mio-table thead tr.sub th { top: 35px; z-index: 3; font-weight: 700; font-size: 11px; color: #61708A; }
.mio-table thead .grp-q    { background: #EAF1FF; }
.mio-table thead .grp-year { background: #EAF1FF; color: #032A63; border-left: 2px solid #BFD3F2; border-right: 2px solid #BFD3F2; }
.mio-table thead .sub-year { background: #EAF1FF; }
.mio-table thead .grp-plan { background: #f3f0fb; color: #4c1d95; }
.mio-table thead .sub-f { background: #F7F9FC; }
.mio-table thead .sub-s { background: #EAF1FF; }

/* ── Комірка-якір (захід), закріплена зліва ── */
.mio-table th.m-anchor, .mio-table td.m-anchor {
    position: sticky;
    left: 0;
    z-index: 2;
    width: 360px;
    min-width: 360px;
    max-width: 360px;
    text-align: left;
    border-right: 2px solid #DCE4F0;
}
.mio-table thead th.m-anchor { z-index: 4; background: #EAF1FF; vertical-align: middle; }
.mio-table td.m-anchor { background: #ffffff; padding: 9px 12px; vertical-align: top; }
.mio-table tbody tr:nth-child(even) td.m-anchor { background: #F7F9FC; }
.mio-table tbody tr:hover td.m-anchor { background: #EAF1FF; }

.m-codeline { display: flex; align-items: center; flex-wrap: wrap; gap: 5px; margin-bottom: 3px; }
.m-code {
    font-weight: 900; color: #032A63; font-size: 12.5px;
    background: #EAF1FF; border: 1px solid #BFD3F2;
    padding: 1px 7px; border-radius: 6px; letter-spacing: .01em;
}
.m-name { font-weight: 700; color: #032A63; line-height: 1.32; font-size: 12.5px; }
.m-ind {
    color: #61708A; font-size: 11px; line-height: 1.3; margin-top: 3px;
    display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical;
    overflow: hidden;
}
.tag {
    font-size: 9.5px; font-weight: 800; padding: 1px 6px; border-radius: 20px;
    letter-spacing: .02em; white-space: nowrap;
}
.tag-goal { background: #EAF1FF; color: #032A63; border: 1px solid #DCE4F0; }
.tag-task { background: #E4F5EC; color: #00A8A8; border: 1px solid #b8e6d7; }
.tag-unit { background: #FDF3D8; color: #8A6400; border: 1px solid #FDF3D8; }

/* ── Комірки даних ── */
.mio-table tbody td {
    padding: 8px 10px;
    border: 1px solid #DCE4F0;
    text-align: center;
    vertical-align: middle;
    background: #ffffff;
    white-space: normal;
    overflow-wrap: anywhere;
    line-height: 1.32;
}
.mio-table tbody td > div, .mio-table tbody td > span { max-height:74px; overflow:hidden; display:block; }
.mio-table tbody td > div:hover, .mio-table tbody td > span:hover { overflow:auto; }
.mio-table tbody tr:nth-child(even) td { background: #F7F9FC; }
.mio-table tbody tr:hover td { background: #EAF1FF; }
.mio-table tbody tr:last-child td { border-bottom: none; }

.m-fact { font-weight: 700; color: #032A63; font-variant-numeric: tabular-nums; }
.m-empty { color: #DCE4F0; font-weight: 700; }
.m-plan { font-weight: 800; color: #132238; font-variant-numeric: tabular-nums;
          background: #F7F9FC !important; }
.m-styear { border-left: 1px solid #EAF1FF; }

/* ── Чипи стану ── */
.tchip {
    display: inline-block; font-weight: 800; font-size: 10.5px;
    padding: 2px 8px; border-radius: 20px; white-space: nowrap; line-height: 1.5;
    border: 1px solid transparent;
}
.tchip.lg { font-size: 11px; padding: 3px 10px; }
.tchip.done     { background: #E4F5EC; color: #0C713A; border-color: #1E9E57; }
.tchip.partial  { background: #FDF3D8; color: #8A6400; border-color: #F4B400; }
.tchip.notdone  { background: #FBE5E5; color: #DC4A4A; border-color: #DC4A4A; }
.tchip.notyet   { background: #F7F9FC; color: #61708A; border-color: #DCE4F0; }
.tchip.obsolete { background: #ede9fe; color: #5b21b6; border-color: #ddd6fe; }

/* ── Прогрес-бар «Факт/План» ── */
.m-ratio { min-width: 120px; }
.rbar {
    position: relative; height: 22px; border-radius: 7px; overflow: hidden;
    background: #F7F9FC; border: 1px solid #DCE4F0; min-width: 96px;
}
.rfill { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 7px 0 0 7px; }
.rbar.done .rfill     { background: #118847; }
.rbar.partial .rfill  { background: #FF7A45; }
.rbar.notdone .rfill  { background: #DC4A4A; }
.rbar.notyet .rfill   { background: #DCE4F0; }
.rlabel {
    position: relative; z-index: 1; display: block; text-align: center;
    line-height: 22px; font-size: 11px; font-weight: 800; color: #032A63;
    font-variant-numeric: tabular-nums; text-shadow: 0 1px 2px rgba(255,255,255,.6);
}

/* ── Streamlit widget overrides ── */
div[data-testid="stSelectbox"] div[data-baseweb="select"] > div,
div[data-testid="stMultiSelect"] div[data-baseweb="select"] > div {
    background-color: #EAF1FF !important;
    border: 1px solid #BFD3F2 !important;
    border-radius: 10px !important;
    min-height: 40px !important;
}

div[data-testid="stSelectbox"] label,
div[data-testid="stMultiSelect"] label {
    font-weight: 750 !important;
    color: #132238 !important;
}

/* ── KPI grid ── */
.kpi-grid {
    display: grid;
    gap: clamp(8px, 1.2vw, 14px);
    margin: 6px 0 4px 0;
}

.kpi-grid-4 { grid-template-columns: repeat(4, 1fr); }
.kpi-grid-5 { grid-template-columns: repeat(5, 1fr); }
.kpi-grid-6 { grid-template-columns: repeat(6, 1fr); }
.kpi-grid-8 { grid-template-columns: repeat(4, 1fr); }

.kpi-card {
    border-radius: 10px;
    padding: clamp(10px, 1.4vw, 16px);
    border: 1px solid transparent;
    display: flex;
    flex-direction: column;
    gap: 2px;
}

.kpi-title {
    font-size: clamp(10px, 0.85vw, 12px);
    font-weight: 700;
    color: #61708A;
    min-height: 28px;
    line-height: 1.3;
}

.kpi-value {
    font-size: clamp(22px, 2.5vw, 32px);
    font-weight: 900;
    color: #032A63;
    line-height: 1;
    margin-top: 2px;
}

.kpi-pct {
    font-size: clamp(11px, 0.95vw, 13px);
    font-weight: 700;
    color: #61708A;
    margin-top: 4px;
}

.kpi-blue   { background: #EAF1FF; border-color: #BFD3F2; }
.kpi-green  { background: #E4F5EC; border-color: #1E9E57; }
.kpi-red    { background: #FBE5E5; border-color: #DC4A4A; }
.kpi-yellow { background: #FDF3D8; border-color: #F4B400; }
.kpi-gray   { background: #F7F9FC; border-color: #DCE4F0; }
.kpi-teal   { background: #E4F5EC; border-color: #00A8A8; }
.kpi-indigo { background: #EAF1FF; border-color: #BFD3F2; }

/* ── Integral score block ── */
.integral-block {
    background: #032A63;
    border-radius: 14px;
    padding: 24px 28px;
    color: white;
    text-align: center;
    box-shadow: 0 8px 24px rgba(0,91,187,0.25);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    min-height: 200px;
}

.integral-label {
    font-size: clamp(11px, 1vw, 13px);
    font-weight: 700;
    color: #8A96A8;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin-bottom: 8px;
}

.integral-value {
    font-size: clamp(40px, 5vw, 64px);
    font-weight: 900;
    color: #ffffff;
    line-height: 1;
    margin-bottom: 8px;
}

.integral-level {
    font-size: clamp(12px, 1.1vw, 15px);
    font-weight: 700;
    padding: 5px 14px;
    border-radius: 20px;
    margin-top: 6px;
}

/* ── Goal row (like on screenshot) ── */
.goal-row {
    background: #ffffff;
    border: 1px solid #DCE4F0;
    border-radius: 10px;
    margin-bottom: 10px;
    overflow: hidden;
}

.goal-row-header {
    display: flex;
    align-items: center;
    padding: 12px 16px;
    gap: 12px;
    background: #F7F9FC;
    border-bottom: 1px solid #DCE4F0;
}

.goal-code-badge {
    background: #005BBB;
    color: white;
    border-radius: 6px;
    padding: 3px 10px;
    font-size: 12px;
    font-weight: 800;
    white-space: nowrap;
}

.goal-name-text {
    font-size: clamp(12px, 1.1vw, 14px);
    font-weight: 700;
    color: #032A63;
    flex: 1;
    line-height: 1.35;
}

.goal-score-text {
    font-size: clamp(14px, 1.3vw, 18px);
    font-weight: 900;
    white-space: nowrap;
}

.goal-score-green  { color: #118847; }
.goal-score-yellow { color: #FF7A45; }
.goal-score-red    { color: #DC4A4A; }

/* ── Progress bar ── */
.prog-bar-bg {
    background: #DCE4F0;
    border-radius: 99px;
    height: 8px;
    overflow: hidden;
    margin: 10px 16px;
}

.prog-bar-fill {
    height: 100%;
    border-radius: 99px;
    transition: width 0.4s;
}

/* ── Insight items ── */
.insight-item {
    background: #F7F9FC;
    border-left: 4px solid #005BBB;
    border-radius: 0 8px 8px 0;
    padding: clamp(8px, 1vw, 12px) clamp(12px, 1.5vw, 16px);
    margin-bottom: 8px;
    font-size: clamp(12px, 1vw, 14px);
    color: #132238;
    line-height: 1.5;
}

.insight-item.warn   { border-left-color: #FF7A45; background: #FDF3D8; }
.insight-item.danger { border-left-color: #DC4A4A; background: #FBE5E5; }
.insight-item.success { border-left-color: #118847; background: #E4F5EC; }
.insight-item.info   { border-left-color: #00A8A8; background: #EAF1FF; }

/* ── Methodology box ── */
.methodology-box {
    background: #F7F9FC;
    border: 1px solid #DCE4F0;
    border-radius: 10px;
    padding: 16px 20px;
    font-size: clamp(11px, 0.95vw, 14px);
    color: #61708A;
    line-height: 1.7;
}

.methodology-box ol {
    padding-left: 20px;
    margin: 10px 0 0 0;
}

.methodology-box li {
    margin-bottom: 6px;
}

/* ── Divider ── */
.vis-separator {
    border: none;
    border-top: 1px solid #DCE4F0;
    margin: 22px 0;
}

/* ── Footer ── */
.footer {
    text-align: center;
    color: #8A96A8;
    font-size: clamp(10px, 0.9vw, 12px);
    margin-top: 40px;
    padding: 18px 0 10px;
    border-top: 1px solid #DCE4F0;
}

.footer strong { color: #61708A; }

@media (max-width: 900px) {
    .kpi-grid-4, .kpi-grid-5, .kpi-grid-6, .kpi-grid-8 {
        grid-template-columns: repeat(2, 1fr);
    }
    .header-card { flex-direction: column; }
}
</style>
""", unsafe_allow_html=True)


# ============================================================
# HELPERS
# ============================================================




def clamp(value, low=0.0, high=120.0):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return max(low, min(high, float(value)))





def level_color(score):
    if score is None:
        return "#8A96A8"
    if score >= 80:
        return "#118847"
    if score >= 50:
        return "#FF7A45"
    return "#DC4A4A"





def extract_main_ssp_index(value):
    """
    Extracts the main SSP index from the department field.
    Example: "20 Директорат..." → "20".
    """
    match = re.search(r"\d+", raw_value(value))
    return match.group(0) if match else ""


# ============================================================
# DATA LOADING — DUAL STREAM ARCHITECTURE
# ============================================================
# Stream 1 (Excel): strategic matrix structure and annual plan values
#   Страт_матриця → hierarchy, departments, indicators, targets
# Stream 2 (Supabase): measures execution data (approved submissions)
# ============================================================




@st.cache_data
def load_strat_matrix():
    """ЄДИНЕ джерело — core.strategic_data (правка К1)."""
    return core_load_strat_matrix()


def load_monitoring_requests():
    """ЄДИНЕ джерело — core.monitoring_data (правки К2, П2)."""
    return monitoring_data.load_monitoring_requests()


# ============================================================
_MIO_GT_YEARS = PLAN_YEARS


def kpi_card(label, value, color="gray", pct_label=""):
    pct_html = f'<div class="kpi-pct">{pct_label}</div>' if pct_label else ""
    return (
        f'<div class="kpi-card kpi-{color}">'
        f'<div class="kpi-title">{label}</div>'
        f'<div class="kpi-value">{value}</div>'
        f'{pct_html}'
        f'</div>'
    )


def insight(text, kind=""):
    cls = f"insight-item {kind}".strip()
    return f'<div class="{cls}">{text}</div>'


# ============================================================
# ФОРМУЛИ РЕЖИМІВ — «реальна» (як фактично закладено в коді) +
# «спрощена» (простими словами). ВАЖЛИВО: текст нижче звірений
# безпосередньо з робочими функціями розрахунку (mio_fact_plan_ratio,
# mio_year_status, rv_period_score, rv_year_score, rv_final_result,
# rv_averageif, rv_goal_final_result, mio_gt_progress_score,
# mio_gt_change, build_integral_table, build_financing_table) — а НЕ
# переписаний з коментарів-документації над ними. Якщо колись формулу
# в коді буде змінено, цей текст теж потрібно оновити вручну.
# ============================================================

def _formula_row(label, real, simple):
    return (
        f'<div class="formula-row">'
        f'<div class="f-label">{_esc(label)}</div>'
        f'<div class="f-real">{real}</div>'
        f'<div class="f-simple">{simple}</div>'
        f'</div>'
    )


def render_formula_box(title, rows, note=None):
    html = f'<div class="formula-box"><div class="fb-title">{_esc(title)}</div>'
    html += (
        '<div class="formula-row" style="border-top:none;padding-top:0;padding-bottom:6px;">'
        '<div class="f-label" style="color:#8A96A8;">Крок</div>'
        '<div class="f-label" style="color:#8A96A8;">Формула (як реально в коді)</div>'
        '<div class="f-label" style="color:#8A96A8;">Простими словами</div>'
        '</div>'
    )
    for label, real, simple in rows:
        html += _formula_row(label, real, simple)
    if note:
        html += f'<div class="fb-note">{note}</div>'
    html += '</div>'
    st.markdown(html, unsafe_allow_html=True)



FORMULA_MZAHODY = [
    ("Факт / план за рік",
     "Числовий факт ÷ додатний план × 100, максимум 100%.<br>"
     "Для «так/ні» з планом «так»: факт «так» → 100%, «ні» → 0%.",
     "Беремо погоджений факт IV кварталу як річний зріз. "
     "Позначка «в/а» має пріоритет за втрати актуальності в одному з трьох проміжних періодів."),
    ("Стан за рік",
     "100% → «Виконано». Від 75% до 100% → «Частково виконано». "
     "Менше 75% → «Не виконано».",
     "До початку заходу — «Не настав час». Порожній факт, відсутній план і помилкові значення мають окремі позначки."),
]

FORMULA_RV_MEAS = [
    ("Бал за проміжний період",
     "Стани перетворюються на 100%, 75%, 0%, «х» або «в/а».",
     "До числового середнього входять і нульові бали."),
    ("Річний бал і результат",
     "Факт / план ÷ 100. Часткове виконання починається з 75% включно.",
     "Майбутній захід, втрата актуальності та відсутність оцінки відображаються окремо."),
]

FORMULA_RV_GOALS = [
    ("Бал завдання",
     "Середнє числових балів усіх заходів завдання.",
     "Текстові позначки та помилки не входять у середнє."),
    ("Бал стратегічної цілі",
     "Середнє числових балів завдань відповідної цілі.",
     "Кожне оцінене завдання має однакову вагу незалежно від кількості його заходів."),
    ("Кінцевий результат",
     "Пороги — 100% та 75%. За відсутності бала перевіряються стани заходів.",
     "Окремо відображаються «Не настав час», «Втратило актуальність» і «Немає оцінки»."),
]

FORMULA_MIO_GT = [
    ("Зміна до попереднього року",
     "Факт року ÷ факт попереднього року × 100.",
     "Для «так/ні» та за відсутності порівнюваних значень клітинка порожня."),
    ("Оцінка прогресу",
     "База: 2025 → 2024 → 2021. Для цілей порівнюються річні темпи, для завдань — факт і орієнтир.",
     "Оцінка враховує напрям зміни, бінарні показники та нульові або від’ємні значення. "
     "Для 2029 року використано орієнтир 2028 року відповідно до формули моделі."),
]

FORMULA_INTEGRAL = [
    ("Інтегральна оцінка",
     "20% × виконання заходів + 30% × оцінка завдань + 50% × прогрес індикаторів цілі.",
     "Оцінка є числом, коли всі три складові мають числові значення. Виміряний нуль входить до розрахунку."),
]


FORMULA_FINANCING = [
    ("15. % фінансового<br>виконання",
     "Факт_бюджет_млрд ÷ План_бюджет_млрд × 100",
     "Скільки відсотків запланованого бюджету фактично освоєно."),
    ("16. Стан виконання<br>заходу, %",
     "Бал_РІК заходу (з режиму «РВ (Заходи)») × 100",
     "Той самий фізичний бал виконання заходу, просто переведений у "
     "відсотки для порівняння з фінансовим показником поруч."),
    ("17. Коефіцієнт<br>еластичності",
     "% фінансового виконання ÷ Стан виконання заходу, %",
     "≈ 1 — гроші витрачаються пропорційно результату. &gt; 1 — витрачено "
     "більше, ніж досягнуто фізично. &lt; 1 — результат випереджає "
     "освоєння бюджету."),
]


# ============================================================
# LOAD DATA
# ============================================================

strat_df      = load_strat_matrix()
monitoring_df = load_monitoring_requests()

# Пункт 1 нового ТЗ: звужуємо тут лише monitoring_df (подання, без
# ризику для ієрархії цілей/завдань). strat_df навмисно НЕ звужуємо
# на цьому рівні — у ньому перемішані рядки стратегічних цілей,
# завдань і заходів, і "Головний виконавець" для рядків
# цілей/завдань в Excel успадкований через об'єднані комірки (не є
# надійним індикатором власника). Звуження заходів застосовується
# нижче, у кожному режимі сторінки окремо — через ті самі st_filter,
# що вже й керують відбором ССП у цьому режимі.
monitoring_df = filter_requests_for_user(
    monitoring_df, current_user, ssp_columns=["department"], page_key="Оцінка МіО"
)
monitoring_df = exclude_locked_periods(monitoring_df)

# ============================================================
# ДЖЕРЕЛО ДАНИХ: ПІДТВЕРДЖЕНІ / ОПЕРАТИВНА ОЦІНКА (правка №6)
# ============================================================
# Усі режими цієї сторінки фільтрують подання за статусом «Погоджено».
# В оперативному режимі до підтверджених додаються подання, які координатор
# уже пропустив далі по схемі; ті з них, де значення ≥ річного орієнтира,
# авто-зараховуються як «Виконано» (⚡). Пріоритет підтверджених — по кожному
# заходу. Ручні закриття (офіційні) враховуються в обох режимах.

_mio_defaults = {
    "data_mode": operational.MODE_CONFIRMED,
    "active_mode": "📋 М_заходи",
    "years": [PLAN_YEARS[0]],
    "deputies": [],
}
_mio_applied = st.session_state.setdefault("mio_filters_applied_v19", _mio_defaults.copy())
mio_data_mode = _mio_applied.get("data_mode", operational.MODE_CONFIRMED)
selected_deputies = _mio_applied.get("deputies", [])
mio_years = sorted(_mio_applied.get("years") or [PLAN_YEARS[0]])

def save_mio_filters():
    previous = st.session_state["mio_filters_applied_v19"]
    applied = {
        "data_mode": st.session_state["mio_data_source_mode_pending"],
        "active_mode": st.session_state.get("mio_mode") or MODE_MZAHODY,
        "years": sorted(st.session_state["mio_years"] or [PLAN_YEARS[0]]),
        "deputies": list(st.session_state["mio_deputies"]),
    }
    if previous != applied:
        st.session_state.pop("mio_export_files_v19", None)
    st.session_state["mio_filters_applied_v19"] = applied


def reset_mio_filters():
    st.session_state["mio_filters_applied_v19"] = _mio_defaults.copy()
    st.session_state["mio_data_source_mode_pending"] = _mio_defaults["data_mode"]
    st.session_state["mio_mode"] = MODE_MZAHODY
    st.session_state["mio_years"] = _mio_defaults["years"].copy()
    st.session_state["mio_deputies"] = []
    st.session_state.pop("mio_export_files_v19", None)


st.session_state.setdefault("mio_data_source_mode_pending", mio_data_mode)
st.radio(
    "Джерело даних для розрахунків",
    operational.MODE_OPTIONS,
    horizontal=True,
    key="mio_data_source_mode_pending",
    help=operational.MODE_HELP,
)
deputies_for_mio = deputy_options(
    strat_df.loc[strat_df["object_type"].eq("measure"), "deputy_minister_raw"]
)
strat_df = plan_for_deputies(strat_df, selected_deputies)
if selected_deputies and not monitoring_df.empty:
    monitoring_df = monitoring_df[monitoring_df["strat_code"].map(raw_value).isin(strat_df["code"])]

st.caption(f"Застосований режим джерела даних — {mio_data_mode}.")

mio_auto_list = []
if mio_data_mode == operational.MODE_OPERATIONAL and not monitoring_df.empty:
    _mio_targets = operational.build_target_map(strat_df)
    monitoring_df, mio_auto_list = operational.apply_operational_mode(monitoring_df, _mio_targets)
    _op_n = int(monitoring_df["_operational"].sum()) if "_operational" in monitoring_df.columns else 0
    st.caption(
        f"⚡ Оперативний режим: додатково враховано {_op_n} подань(ня) після координатора, "
        f"з них авто-зараховано як виконані: {len(mio_auto_list)}."
    )
    if mio_auto_list:
        with st.expander(f"⚡ Авто-зараховані заходи: {len(mio_auto_list)} — деталі"):
            st.caption(operational.auto_completed_caption(mio_auto_list))
            render_readonly_table(pd.DataFrame(mio_auto_list).rename(columns={
                    "code": "Код заходу", "year": "Рік", "quarter": "Квартал",
                    "value": "Подане значення", "target": "Річний орієнтир",
                    "approval_status": "Поточний етап погодження",
                }))
else:
    st.caption("✅ Розрахунок лише за заявками, що пройшли всі етапи схеми погодження.")

# Manual closeouts use the same source in MіO and Analytics.
monitoring_df = append_confirmed_closeout_facts(monitoring_df, include_incomplete=False)
monitoring_df = exclude_locked_periods(filter_requests_for_user(
    monitoring_df, current_user, ssp_columns=["department"], page_key="Оцінка МіО"
))
if selected_deputies and not monitoring_df.empty:
    monitoring_df = monitoring_df[monitoring_df["strat_code"].map(raw_value).isin(strat_df["code"])]

# ============================================================
# HEADER
# ============================================================

st.markdown('<div class="ua-stripe"></div>', unsafe_allow_html=True)
st.markdown("""
<div class="ministry-label">
🇺🇦 Міністерство економіки та довкілля України
</div>
""", unsafe_allow_html=True)

st.markdown(f"""
<div class="header-card">
    <div class="header-main">
        <div class="header-title">Оцінка стратегічних результатів</div>
        <div class="header-subtitle">
            Сторінка призначена для розрахунку оцінки виконання стратегічного плану за ієрархічною моделлю: захід → завдання → стратегічна ціль → інтегральна оцінка. До розрахунку включаються виключно погоджені результати моніторингу. Дані за непогодженими заявками залишаються доступними для адміністрування, але не враховуються під час формування оцінки.
        </div>
    </div>
    <div class="header-pills">
        <div class="pill">📊 Оцінка стратегічних результатів</div>
        <div class="pill">🗄 ВИХІДНА_СМ(Новий) + Supabase</div>
        <div class="pill">✅ Погоджені результати</div>
        <div class="pill">🕐 {now_kyiv().strftime("%d.%m.%Y %H:%M")}</div>
    </div>
</div>
""", unsafe_allow_html=True)


# ============================================================
# РЕЖИМИ (вкладки Excel) — перемикають увесь вміст сторінки
# ============================================================
# Кожен режим відповідає аркушу методичної моделі Excel. Реалізовується
# поетапно. Перший реалізований режим — «М_заходи».
# ============================================================

MODE_MZAHODY   = "📋 М_заходи"
MODE_RV_MEAS   = "🧮 РВ (Заходи)"
MODE_RV_GOALS  = "🎯 РВ (СЦ, Завдання)"
MODE_MIO_GT    = "📊 МіО цілі/завдання"
MODE_INTEGRAL  = "🏛 Інт_Оцінка"
MODE_FINANCING = "💰 МіО Фінансування"
MODE_INFOGR_SC = "📈 Інфограф СЦ"
MODE_INFOGR_SCZZ = "📉 Інфограф_СЦ.З.з"

MIO_MODES = [MODE_MZAHODY, MODE_RV_MEAS, MODE_RV_GOALS, MODE_MIO_GT,
             MODE_INTEGRAL, MODE_FINANCING, MODE_INFOGR_SC, MODE_INFOGR_SCZZ]
IMPLEMENTED_MODES = {MODE_MZAHODY, MODE_RV_MEAS, MODE_RV_GOALS, MODE_MIO_GT,
                     MODE_INTEGRAL, MODE_FINANCING}

st.markdown('<div class="mio-modebar-wrap">', unsafe_allow_html=True)
st.markdown(
    '<div class="mio-modebar-meta">🗂️ Режим (аркуш методики) — перемикає весь вміст сторінки</div>',
    unsafe_allow_html=True
)
active_mode = _mio_applied.get("active_mode", MODE_MZAHODY)
st.session_state.setdefault("mio_mode", active_mode)
st.session_state.setdefault("mio_years", mio_years)
st.session_state.setdefault("mio_deputies", [
    name for name in selected_deputies if name in deputies_for_mio
])
if hasattr(st, "segmented_control"):
    st.segmented_control(
        "Режим", MIO_MODES,
        label_visibility="collapsed", key="mio_mode",
    )
else:
    st.radio(
        "Режим", MIO_MODES, horizontal=True,
        label_visibility="collapsed", key="mio_mode",
    )
st.markdown('</div>', unsafe_allow_html=True)

mio_year_col, mio_deputy_col = st.columns([1, 1])
with mio_year_col:
    st.multiselect("Роки", list(PLAN_YEARS), key="mio_years")
with mio_deputy_col:
    st.multiselect(
        "Заступник Міністра",
        deputies_for_mio,
        placeholder="Усі заступники",
        key="mio_deputies",
        help="Заходи відбираються за головним ССП. Показники цілей і завдань відображаються для відповідних гілок плану.",
    )

mio_apply_col, mio_reset_col = st.columns(2)
with mio_apply_col:
    st.button(
        "Застосувати обрані параметри", type="primary", use_container_width=True,
        key="mio_apply_filters_v19", on_click=save_mio_filters,
    )
with mio_reset_col:
    st.button(
        "Скинути параметри", use_container_width=True,
        key="mio_reset_filters_v19", on_click=reset_mio_filters,
    )
if selected_deputies:
    names = ", ".join(selected_deputies)
    st.caption(f"Відбір за заступниками Міністра — {names}.")


# ============================================================
# РЕЖИМ «М_заходи» — РЕНДЕР
# ============================================================

_MIO_STATUS_CLASS = {
    ST_DONE:     "done",
    ST_PARTIAL:  "partial",
    ST_NOTDONE:  "notdone",
    ST_NOTYET:   "notyet",
    ST_OBSOLETE: "obsolete",
}
_MIO_STATUS_SHORT = {
    ST_DONE:     "Вик.",
    ST_PARTIAL:  "Частк.",
    ST_NOTDONE:  "Не вик.",
    ST_NOTYET:   "—",
    ST_OBSOLETE: "В/а",
}


def _esc(value):
    return html.escape(raw_value(value))


def _mio_fmt_ratio(val):
    if isinstance(val, (int, float)):
        return f"{val:.2f}%"
    return str(val)


def _fact_cell_html(val):
    """Числовий факт за період (компактно)."""
    t = raw_value(val)
    if not t or t.lower() in ("nan", "none"):
        return '<td class="m-fact m-empty">·</td>'
    return f'<td class="m-fact">{_esc(t)}</td>'


def _status_cell_html(status, short=True):
    """Кольоровий чип стану виконання."""
    if not status:
        return '<td class="m-st"><span class="m-empty">·</span></td>'
    cls = _MIO_STATUS_CLASS.get(status, "notyet")
    label = _MIO_STATUS_SHORT.get(status, status) if short else status
    return (f'<td class="m-st"><span class="tchip {cls}" title="{_esc(status)}">'
            f'{_esc(label)}</span></td>')


def _year_status_cell_html(status):
    """Стан за РІК — повний чип (ключова колонка)."""
    if not status:
        return '<td class="m-styear"><span class="m-empty">·</span></td>'
    cls = _MIO_STATUS_CLASS.get(status, "notyet")
    return (f'<td class="m-styear"><span class="tchip lg {cls}">'
            f'{_esc(status)}</span></td>')


def _ratio_cell_html(val):
    """Співвідношення Факт/План — прогрес-бар + значення, або чип «х»/«в/а»."""
    if isinstance(val, (int, float)):
        if val >= 100:
            cls = "done"
        elif val >= 75:
            cls = "partial"
        else:
            cls = "notdone"
        width = max(2, min(100, val))
        label = f"{val:.2f}%".replace(".0%", "%")
        return (
            '<td class="m-ratio">'
            f'<div class="rbar {cls}"><div class="rfill" style="width:{width:.0f}%;"></div>'
            f'<span class="rlabel">{label}</span></div></td>'
        )
    if val == "в/а":
        return '<td class="m-ratio"><span class="tchip obsolete" title="Втратило актуальність">в/а</span></td>'
    return f'<td class="m-ratio"><span class="tchip notyet">{_esc(val) or "·"}</span></td>'


def _measure_anchor_html(row):
    """Багаторядкова комірка-якір: код + назва + індикатор + теги (СЦ/завд./од.)."""
    code = _esc(row["Захід"])
    name = _esc(row["Назва заходу"])
    indicator = _esc(row["Індикатор"])
    unit = _esc(row["Од. виміру"])
    goal = _esc(row["Стратегічна ціль"])
    task = _esc(row["Завдання"])
    goal_short = goal.split(".")[0] if goal else ""
    task_code = task.split(" ")[0] if task else ""
    tags = ""
    if goal_short:
        tags += f'<span class="tag tag-goal" title="{goal}">СЦ {goal_short}</span>'
    if task_code:
        tags += f'<span class="tag tag-task" title="{task}">Завд. {_esc(task_code)}</span>'
    if unit:
        tags += f'<span class="tag tag-unit" title="Одиниця виміру">{unit}</span>'
    ind_html = f'<div class="m-ind" title="{indicator}">{indicator}</div>' if indicator else ""
    return (
        '<td class="m-anchor">'
        f'<div class="m-codeline"><span class="m-code">{code}</span>{tags}</div>'
        f'<div class="m-name" title="{name}">{name}</div>'
        f'{ind_html}'
        '</td>'
    )


def _build_mio_table_html(df):
    """Збирає повний HTML красивої таблиці режиму «М_заходи»."""
    head = """
    <div class="mio-tablewrap">
    <table class="mio-table">
      <thead>
        <tr class="grp">
          <th class="m-anchor sticky-h" rowspan="2">Захід</th>
          <th colspan="2" class="grp-q">I квартал</th>
          <th colspan="2" class="grp-q">I півріччя</th>
          <th colspan="2" class="grp-q">9 місяців</th>
          <th colspan="2" class="grp-year">РІК</th>
          <th rowspan="2" class="grp-plan">План</th>
          <th rowspan="2" class="grp-plan">Факт / План</th>
          <th rowspan="2" class="grp-plan">Стан за строками</th>
          <th rowspan="2" class="grp-plan">Відхилення від строку</th>
        </tr>
        <tr class="sub">
          <th class="sub-f">Факт</th><th class="sub-s">Стан</th>
          <th class="sub-f">Факт</th><th class="sub-s">Стан</th>
          <th class="sub-f">Факт</th><th class="sub-s">Стан</th>
          <th class="sub-f">Факт</th><th class="sub-s sub-year">Стан</th>
        </tr>
      </thead>
      <tbody>
    """
    rows = []
    for _, r in df.iterrows():
        plan = _esc(r["План (ціль. орієнтир)"]) or "·"
        cells = (
            _measure_anchor_html(r)
            + _fact_cell_html(r["Факт · I кв"]) + _status_cell_html(r["Стан · I кв"])
            + _fact_cell_html(r["Факт · I пів"]) + _status_cell_html(r["Стан · I пів"])
            + _fact_cell_html(r["Факт · 9 міс"]) + _status_cell_html(r["Стан · 9 міс"])
            + _fact_cell_html(r["Факт · РІК"]) + _year_status_cell_html(r["Стан · РІК"])
            + f'<td class="m-plan">{plan}</td>'
            + _ratio_cell_html(r["Факт/План, %"])
            + _status_cell_html(r["Стан за строками"], short=False)
            + _fact_cell_html(r["Відхилення від строку"])
        )
        rows.append(f"<tr>{cells}</tr>")
    tail = "</tbody></table></div>"
    return head + "".join(rows) + tail


def _render_mzahody_year(strat_df, monitoring_df, year):
    df_full = build_mio_measures_table(strat_df, monitoring_df, year)
    if df_full.empty:
        st.info("Немає заходів для відображення.")
        return

    # ── KPI за РІК (по всьому портфелю року) ──
    sc = df_full["Стан · РІК"].value_counts().to_dict()
    n_total    = len(df_full)
    kpis = "".join([
        kpi_card("Усього заходів", n_total, "gray"),
        kpi_card("Виконано", sc.get(ST_DONE, 0), "green"),
        kpi_card("Частково виконано", sc.get(ST_PARTIAL, 0), "yellow"),
        kpi_card("Не виконано", sc.get(ST_NOTDONE, 0), "red"),
        kpi_card("Не настав час", sc.get(ST_NOTYET, 0), "blue"),
        kpi_card("Втратило актуальність", sc.get(ST_OBSOLETE, 0), "gray"),
    ])
    st.markdown(
        f'<div class="kpi-grid" style="grid-template-columns:repeat(6,1fr);">{kpis}</div>',
        unsafe_allow_html=True
    )

    # ── Фільтри (пошук / стан / стратегічна ціль) ──
    goals = ["Усі"] + sorted(
        [g for g in df_full["Стратегічна ціль"].unique() if raw_value(g)],
        key=code_sort_key
    )
    fcol = st.columns([3, 2.4, 2.6], gap="medium")
    with fcol[0]:
        query = st.text_input(
            "Пошук", placeholder="🔎 код, назва заходу або індикатор…",
            key=f"mio_q_{year}", label_visibility="collapsed"
        )
    with fcol[1]:
        st_filter = st.multiselect(
            "Стан за РІК",
            sorted(df_full["Стан · РІК"].dropna().unique()),
            default=[], key=f"mio_st_{year}", placeholder="Стан за РІК",
            label_visibility="collapsed"
        )
    with fcol[2]:
        goal_sel = st.selectbox(
            "Стратегічна ціль", goals, key=f"mio_goal_{year}",
            label_visibility="collapsed"
        )

    df = df_full.copy()
    if query.strip():
        q = query.strip().lower()
        mask = (
            df["Захід"].astype(str).str.lower().str.contains(q, regex=False)
            | df["Назва заходу"].astype(str).str.lower().str.contains(q, regex=False)
            | df["Індикатор"].astype(str).str.lower().str.contains(q, regex=False)
        )
        df = df[mask]
    if st_filter:
        df = df[df["Стан · РІК"].isin(st_filter)]
    if goal_sel and goal_sel != "Усі":
        df = df[df["Стратегічна ціль"] == goal_sel]

    # ── Легенда + лічильник ──
    st.markdown(f"""
    <div class="mio-legend">
        <span class="mio-chip done"><span class="dot"></span>Виконано (&gt;99.99%)</span>
        <span class="mio-chip partial"><span class="dot"></span>Частково виконано (75–99.99%)</span>
        <span class="mio-chip notdone"><span class="dot"></span>Не виконано (&lt;75%)</span>
        <span class="mio-chip notyet"><span class="dot"></span>Не настав час</span>
        <span class="mio-chip obsolete"><span class="dot"></span>Втратило актуальність</span>
        <span style="margin-left:auto;font-size:12px;color:#61708A;font-weight:700;align-self:center;">
            Показано {len(df)} із {n_total}
        </span>
    </div>
    """, unsafe_allow_html=True)

    if df.empty:
        st.info("За обраними фільтрами заходів не знайдено.")
    else:
        st.markdown(_build_mio_table_html(df), unsafe_allow_html=True)

    # ── Експорт ──
    csv = df_full.copy()
    csv["Факт/План, %"] = csv["Факт/План, %"].map(_mio_fmt_ratio)
    st.download_button(
        f"⬇️ Завантажити таблицю за {year} рік (CSV)",
        data=csv.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"М_заходи_{year}.csv",
        mime="text/csv",
        key=f"mio_dl_{year}",
    )


def render_mode_mzahody(strat_df, monitoring_df, years):
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-title">М_заходи · моніторинг виконання заходів</div>',
        unsafe_allow_html=True
    )
    if _MIO_NAME_GUARD_EXCLUDED.get("count"):
        st.caption(
            f"ℹ️ {_MIO_NAME_GUARD_EXCLUDED['count']} подань(ня) не враховано в оцінці: "
            "збережена назва заходу не відповідає поточній назві цього коду "
            "в Страт_матриці (захист після актуалізації плану). "
            "Записи збережені в базі та журналах."
        )
    st.markdown(
        "<div style='font-size:13px;color:#61708A;margin-bottom:8px;line-height:1.5;'>"
        "Квартальні значення (Факт + Стан виконання за I квартал, I півріччя, 9 місяців) "
        "підтягуються з погоджених результатів моніторингу. "
        "Стан виконання за <b>РІК</b> та <b>Співвідношення Факту і Плану</b> "
        "обчислюються за формулами методичної моделі (аркуш «М_заходи»)."
        "</div>",
        unsafe_allow_html=True
    )
    with st.expander("🧮 Формули цього режиму (реальні + простими словами)"):
        render_formula_box("М_заходи — 2 формули", FORMULA_MZAHODY)
    if len(years) == 1:
        _render_mzahody_year(strat_df, monitoring_df, years[0])
    else:
        ytabs = st.tabs([f"{y} рік" for y in years])
        for tab, y in zip(ytabs, years):
            with tab:
                _render_mzahody_year(strat_df, monitoring_df, y)
    st.markdown('</div>', unsafe_allow_html=True)


# ============================================================
# РЕЖИМ «РВ (Заходи)» — РЕНДЕР
# ============================================================

def _rv_fmt_pct(val):
    """Форматує частку 0–1 у відсоток (формат Excel «0%»):
    1 → «100%», 0.75 → «75%», 0.855 → «85,5%», 0 → «0%»."""
    pct = val * 100
    if float(pct).is_integer():
        return f"{int(pct)}%"
    return f"{pct:.1f}".replace(".", ",") + "%"


def _rv_ball_class(val):
    """Колірний клас чипа за балом (узгоджено з порогами кінцевого результату)."""
    if val >= 1.0:
        return "done"
    if val >= 0.75:
        return "partial"
    return "notdone"


def _rv_ball_cell(val):
    """Бал за квартальний період (G/H/I): число 0–1 або чип «х»/«в/а»."""
    if isinstance(val, (int, float)):
        return (f'<td class="m-st"><span class="tchip {_rv_ball_class(val)}">'
                f'{_rv_fmt_pct(val)}</span></td>')
    if val == "в/а":
        return '<td class="m-st"><span class="tchip obsolete" title="Втратило актуальність">в/а</span></td>'
    return '<td class="m-st"><span class="tchip notyet" title="Не настав час / дані відсутні">х</span></td>'


def _rv_year_cell(val):
    """Бал за РІК (J): прогрес-бар + значення 0–1, або чип «х»/«в/а»."""
    if isinstance(val, (int, float)):
        if val >= 1.0:
            cls = "done"
        elif val >= 0.75:
            cls = "partial"
        else:
            cls = "notdone"
        width = max(2, min(100, val * 100))
        return (
            '<td class="m-ratio">'
            f'<div class="rbar {cls}"><div class="rfill" style="width:{width:.0f}%;"></div>'
            f'<span class="rlabel">{_rv_fmt_pct(val)}</span></div></td>'
        )
    if val == "в/а":
        return '<td class="m-ratio"><span class="tchip obsolete" title="Втратило актуальність">в/а</span></td>'
    return f'<td class="m-ratio"><span class="tchip notyet">{_esc(val) or "·"}</span></td>'


def _build_rv_table_html(df):
    """Збирає HTML красивої таблиці режиму «РВ (Заходи)»."""
    head = """
    <div class="mio-tablewrap">
    <table class="mio-table">
      <thead>
        <tr class="grp">
          <th class="m-anchor sticky-h" rowspan="2">Захід</th>
          <th colspan="3" class="grp-q">Виконання, % (наростаючим)</th>
          <th rowspan="2" class="grp-year">За РІК, %</th>
          <th rowspan="2" class="grp-plan">Кінцевий результат</th>
        </tr>
        <tr class="sub">
          <th class="sub-s">I квартал</th>
          <th class="sub-s">I півріччя</th>
          <th class="sub-s">9 місяців</th>
        </tr>
      </thead>
      <tbody>
    """
    rows = []
    for _, r in df.iterrows():
        cells = (
            _measure_anchor_html(r)
            + _rv_ball_cell(r["Бал · I кв"])
            + _rv_ball_cell(r["Бал · I пів"])
            + _rv_ball_cell(r["Бал · 9 міс"])
            + _rv_year_cell(r["Бал · РІК"])
            + _year_status_cell_html(r["Кінцевий результат"])
        )
        rows.append(f"<tr>{cells}</tr>")
    tail = "</tbody></table></div>"
    return head + "".join(rows) + tail


def _render_rv_meas_year(strat_df, monitoring_df, year):
    df_full = build_rv_measures_table(strat_df, monitoring_df, year)
    if df_full.empty:
        st.info("Немає заходів для відображення.")
        return

    # ── KPI за кінцевим результатом ──
    rc = df_full["Кінцевий результат"].value_counts().to_dict()
    n_total = len(df_full)
    # Середній відсоток за РІК (лише числові значення)
    num_year = [v for v in df_full["Бал · РІК"] if isinstance(v, (int, float))]
    avg_year = sum(num_year) / len(num_year) if num_year else None

    kpis = "".join([
        kpi_card("Усього заходів", n_total, "gray"),
        kpi_card("Виконано", rc.get(ST_DONE, 0), "green"),
        kpi_card("Частково виконано", rc.get(ST_PARTIAL, 0), "yellow"),
        kpi_card("Не виконано", rc.get(ST_NOTDONE, 0), "red"),
        kpi_card("Не настав час", rc.get(ST_NOTYET, 0), "blue"),
        kpi_card(
            "Середнє за РІК, %",
            _rv_fmt_pct(avg_year) if avg_year is not None else "—",
            "gray"
        ),
    ])
    st.markdown(
        f'<div class="kpi-grid" style="grid-template-columns:repeat(6,1fr);">{kpis}</div>',
        unsafe_allow_html=True
    )

    # ── Фільтри (пошук / кінцевий результат / стратегічна ціль) ──
    goals = ["Усі"] + sorted(
        [g for g in df_full["Стратегічна ціль"].unique() if raw_value(g)],
        key=code_sort_key
    )
    fcol = st.columns([3, 2.4, 2.6], gap="medium")
    with fcol[0]:
        query = st.text_input(
            "Пошук", placeholder="🔎 код, назва заходу або індикатор…",
            key=f"rv_q_{year}", label_visibility="collapsed"
        )
    with fcol[1]:
        st_filter = st.multiselect(
            "Кінцевий результат",
            sorted(df_full["Кінцевий результат"].dropna().unique()),
            default=[], key=f"rv_st_{year}", placeholder="Кінцевий результат",
            label_visibility="collapsed"
        )
    with fcol[2]:
        goal_sel = st.selectbox(
            "Стратегічна ціль", goals, key=f"rv_goal_{year}",
            label_visibility="collapsed"
        )

    df = df_full.copy()
    if query.strip():
        q = query.strip().lower()
        mask = (
            df["Захід"].astype(str).str.lower().str.contains(q, regex=False)
            | df["Назва заходу"].astype(str).str.lower().str.contains(q, regex=False)
            | df["Індикатор"].astype(str).str.lower().str.contains(q, regex=False)
        )
        df = df[mask]
    if st_filter:
        df = df[df["Кінцевий результат"].isin(st_filter)]
    if goal_sel and goal_sel != "Усі":
        df = df[df["Стратегічна ціль"] == goal_sel]

    # ── Легенда + лічильник ──
    st.markdown(f"""
    <div class="mio-legend">
        <span class="mio-chip done"><span class="dot"></span>Виконано (&ge; 100%)</span>
        <span class="mio-chip partial"><span class="dot"></span>Частково виконано (75% ≤ … &lt; 100%)</span>
        <span class="mio-chip notdone"><span class="dot"></span>Не виконано (&lt; 75%)</span>
        <span class="mio-chip notyet"><span class="dot"></span>Не настав час (х)</span>
        <span class="mio-chip obsolete"><span class="dot"></span>Втратило актуальність (в/а)</span>
        <span style="margin-left:auto;font-size:12px;color:#61708A;font-weight:700;align-self:center;">
            Показано {len(df)} із {n_total}
        </span>
    </div>
    """, unsafe_allow_html=True)

    if df.empty:
        st.info("За обраними фільтрами заходів не знайдено.")
    else:
        st.markdown(_build_rv_table_html(df), unsafe_allow_html=True)

    # ── Експорт ──
    csv = df_full.copy()
    for col in ["Бал · I кв", "Бал · I пів", "Бал · 9 міс", "Бал · РІК"]:
        csv[col] = csv[col].map(lambda v: _rv_fmt_pct(v) if isinstance(v, (int, float)) else v)
    csv = csv.rename(columns={
        "Бал · I кв":  "Виконання I кв, %",
        "Бал · I пів": "Виконання I пів, %",
        "Бал · 9 міс": "Виконання 9 міс, %",
        "Бал · РІК":   "Виконання за РІК, %",
    })
    st.download_button(
        f"⬇️ Завантажити таблицю за {year} рік (CSV)",
        data=csv.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"РВ_Заходи_{year}.csv",
        mime="text/csv",
        key=f"rv_dl_{year}",
    )


def render_mode_rv_meas(strat_df, monitoring_df, years):
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-title">РВ (Заходи) · розрахунок виконання заходів</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        "<div style='font-size:13px;color:#61708A;margin-bottom:8px;line-height:1.5;'>"
        "Відсоток виконання переводиться зі станів режиму <b>«М_заходи»</b> за довідником моделі: "
        "<b>Виконано → 100%</b>, <b>Частково виконано → 75%</b>, <b>Не виконано → 0%</b>, "
        "<b>Не настав час → «х»</b>, <b>Втратило актуальність → «в/а»</b>. "
        "Показник за <b>РІК</b> дорівнює співвідношенню Факту і Плану (%), а "
        "<b>Кінцевий результат</b> класифікує його (≥ 100% — виконано; 75–100% — частково; інакше — не виконано)."
        "</div>",
        unsafe_allow_html=True
    )
    with st.expander("🧮 Формули цього режиму (реальні + простими словами)"):
        render_formula_box("РВ (Заходи): періоди та річний результат", FORMULA_RV_MEAS)
    if len(years) == 1:
        _render_rv_meas_year(strat_df, monitoring_df, years[0])
    else:
        ytabs = st.tabs([f"{y} рік" for y in years])
        for tab, y in zip(ytabs, years):
            with tab:
                _render_rv_meas_year(strat_df, monitoring_df, y)
    st.markdown('</div>', unsafe_allow_html=True)


# ============================================================
# РЕЖИМ «РВ (СЦ, Завдання)» — РЕНДЕР
# ============================================================

# Локальні стилі ієрархічної таблиці (ціль/завдання)
_RV_GOALS_CSS = """
<style>
.mio-table tr.rv-goal-row > td { background:#F7F9FC; border-top:2px solid #DCE4F0; }
.mio-table tr.rv-goal-row:hover > td { background:#EAF1FF; }
.mio-table td.rv-anchor { padding:9px 12px; }
.mio-table td.rv-anchor .m-code { font-weight:800; }
.mio-table tr.rv-goal-row td.rv-anchor .m-code { color:#032A63; font-size:14px; }
.mio-table tr.rv-goal-row td.rv-anchor .rv-name { font-weight:800; color:#032A63; text-transform:uppercase; letter-spacing:.2px; font-size:12.5px; }
.mio-table td.rv-anchor.rv-task { padding-left:30px; position:relative; }
.mio-table td.rv-anchor.rv-task::before { content:""; position:absolute; left:14px; top:0; bottom:0; width:3px; background:#DCE4F0; border-radius:2px; }
.mio-table td.rv-anchor.rv-task .rv-name { color:#61708A; font-size:12.5px; font-weight:600; }
.rv-badge { display:inline-block; font-size:10px; font-weight:800; padding:1px 7px; border-radius:999px; margin-left:8px; vertical-align:middle; }
.rv-badge.goal { background:#032A63; color:#fff; }
.rv-badge.task { background:#DCE4F0; color:#005BBB; border:1px solid #DCE4F0; }
.rv-cnt { font-size:10.5px; color:#61708A; font-weight:700; margin-left:6px; }
</style>
"""


def _rv_goal_anchor_html(row):
    """Комірка-якір ієрархії: код + назва + бейдж (СЦ/Завд.)."""
    is_goal = row["Тип"] == "goal"
    code = _esc(row["Код"])
    name = _esc(row["Назва"])
    if is_goal:
        cnt = (f'<span class="rv-cnt">{int(row["К-ть завдань"])} завд. · '
               f'{int(row["К-ть заходів"])} зах.</span>')
        return (
            '<td class="m-anchor rv-anchor">'
            f'<div class="m-codeline"><span class="m-code">{code}</span>'
            f'<span class="rv-badge goal">СЦ</span>{cnt}</div>'
            f'<div class="rv-name" title="{name}">{name}</div></td>'
        )
    cnt = f'<span class="rv-cnt">{int(row["К-ть заходів"])} зах.</span>'
    return (
        '<td class="m-anchor rv-anchor rv-task">'
        f'<div class="m-codeline"><span class="m-code">{code}</span>'
        f'<span class="rv-badge task">Завд.</span>{cnt}</div>'
        f'<div class="rv-name" title="{name}">{name}</div></td>'
    )


def _build_rv_goals_table_html(df):
    """Збирає HTML ієрархічної таблиці режиму «РВ (СЦ, Завдання)»."""
    head = """
    <div class="mio-tablewrap">
    <table class="mio-table">
      <thead>
        <tr class="grp">
          <th class="m-anchor sticky-h" rowspan="2">Стратегічна ціль / Завдання</th>
          <th colspan="3" class="grp-q">Виконання, % (наростаючим)</th>
          <th rowspan="2" class="grp-year">За РІК, %</th>
          <th rowspan="2" class="grp-plan">Кінцевий результат</th>
        </tr>
        <tr class="sub">
          <th class="sub-s">I квартал</th>
          <th class="sub-s">I півріччя</th>
          <th class="sub-s">9 місяців</th>
        </tr>
      </thead>
      <tbody>
    """
    rows = []
    for _, r in df.iterrows():
        tr_cls = "rv-goal-row" if r["Тип"] == "goal" else "rv-task-row"
        cells = (
            _rv_goal_anchor_html(r)
            + _rv_ball_cell(r["Бал · I кв"])
            + _rv_ball_cell(r["Бал · I пів"])
            + _rv_ball_cell(r["Бал · 9 міс"])
            + _rv_year_cell(r["Бал · РІК"])
            + _year_status_cell_html(r["Кінцевий результат"])
        )
        rows.append(f'<tr class="{tr_cls}">{cells}</tr>')
    tail = "</tbody></table></div>"
    return head + "".join(rows) + tail


def _render_rv_goals_year(strat_df, monitoring_df, year):
    st.markdown(_RV_GOALS_CSS, unsafe_allow_html=True)
    df_full = build_rv_goals_table(strat_df, monitoring_df, year)
    if df_full.empty:
        st.info("Немає стратегічних цілей для відображення.")
        return

    goals_df = df_full[df_full["Тип"] == "goal"]
    tasks_df = df_full[df_full["Тип"] == "task"]

    # ── KPI за кінцевим результатом ЦІЛЕЙ ──
    rc = goals_df["Кінцевий результат"].value_counts().to_dict()
    num_year = [v for v in goals_df["Бал · РІК"] if isinstance(v, (int, float))]
    avg_year = sum(num_year) / len(num_year) if num_year else None

    kpis = "".join([
        kpi_card("Стратегічних цілей", len(goals_df), "gray"),
        kpi_card("Завдань", len(tasks_df), "gray"),
        kpi_card("Виконано", rc.get(ST_DONE, 0), "green"),
        kpi_card("Частково виконано", rc.get(ST_PARTIAL, 0), "yellow"),
        kpi_card("Не виконано", rc.get(ST_NOTDONE, 0), "red"),
        kpi_card("Не настав час", rc.get(ST_NOTYET, 0), "blue"),
        kpi_card(
            "Середнє за РІК (цілі), %",
            _rv_fmt_pct(avg_year) if avg_year is not None else "—",
            "gray"
        ),
    ])
    st.markdown(
        f'<div class="kpi-grid" style="grid-template-columns:repeat(7,1fr);">{kpis}</div>',
        unsafe_allow_html=True
    )

    # ── Фільтри (пошук / кінцевий результат / рівень) ──
    fcol = st.columns([3, 2.4, 2.6], gap="medium")
    with fcol[0]:
        query = st.text_input(
            "Пошук", placeholder="🔎 код або назва цілі / завдання…",
            key=f"rvg_q_{year}", label_visibility="collapsed"
        )
    with fcol[1]:
        st_filter = st.multiselect(
            "Кінцевий результат",
            sorted(df_full["Кінцевий результат"].dropna().unique()),
            default=[], key=f"rvg_st_{year}", placeholder="Кінцевий результат",
            label_visibility="collapsed"
        )
    with fcol[2]:
        level_sel = st.selectbox(
            "Рівень", ["Цілі + завдання", "Лише стратегічні цілі", "Лише завдання"],
            key=f"rvg_lvl_{year}", label_visibility="collapsed"
        )

    df = df_full.copy()
    if level_sel == "Лише стратегічні цілі":
        df = df[df["Тип"] == "goal"]
    elif level_sel == "Лише завдання":
        df = df[df["Тип"] == "task"]

    if query.strip():
        q = query.strip().lower()
        mask = (
            df["Код"].astype(str).str.lower().str.contains(q, regex=False)
            | df["Назва"].astype(str).str.lower().str.contains(q, regex=False)
        )
        df = df[mask]
    if st_filter:
        df = df[df["Кінцевий результат"].isin(st_filter)]

    # ── Легенда + лічильник ──
    st.markdown(f"""
    <div class="mio-legend">
        <span class="mio-chip done"><span class="dot"></span>Виконано (&ge; 100%)</span>
        <span class="mio-chip partial"><span class="dot"></span>Частково виконано (75% ≤ … &lt; 100%)</span>
        <span class="mio-chip notdone"><span class="dot"></span>Не виконано (&lt; 75%)</span>
        <span class="mio-chip notyet"><span class="dot"></span>Не настав час (х)</span>
        <span style="margin-left:auto;font-size:12px;color:#61708A;font-weight:700;align-self:center;">
            Показано {len(df)} рядків
        </span>
    </div>
    """, unsafe_allow_html=True)

    if df.empty:
        st.info("За обраними фільтрами нічого не знайдено.")
    else:
        st.markdown(_build_rv_goals_table_html(df), unsafe_allow_html=True)

    # ── Експорт ──
    csv = df_full.copy()
    for col in RV_PERIOD_COLS:
        csv[col] = csv[col].map(lambda v: _rv_fmt_pct(v) if isinstance(v, (int, float)) else v)
    csv["Тип"] = csv["Тип"].map({"goal": "Стратегічна ціль", "task": "Завдання"})
    csv = csv.rename(columns={
        "Бал · I кв":  "Виконання I кв, %",
        "Бал · I пів": "Виконання I пів, %",
        "Бал · 9 міс": "Виконання 9 міс, %",
        "Бал · РІК":   "Виконання за РІК, %",
    })
    st.download_button(
        f"⬇️ Завантажити таблицю за {year} рік (CSV)",
        data=csv.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"РВ_СЦ_Завдання_{year}.csv",
        mime="text/csv",
        key=f"rvg_dl_{year}",
    )


def render_mode_rv_goals(strat_df, monitoring_df, years):
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-title">РВ (СЦ, Завдання) · розрахунок виконання за цілями та завданнями</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        "<div style='font-size:13px;color:#61708A;margin-bottom:8px;line-height:1.5;'>"
        "Бали виконання агрегуються вгору з режиму <b>«РВ (Заходи)»</b> за ієрархією кодів: "
        "<b>завдання</b> = середнє балів його <b>заходів</b>, <b>стратегічна ціль</b> = середнє балів її "
        "<b>завдань</b> (дворівнева агрегація). Стани <b>«х»</b> (не настав час) і <b>«в/а»</b> "
        "(втратило актуальність) у середнє <u>не входять</u>. "
        "<b>Кінцевий результат</b> класифікує бал за РІК: <b>= 100%</b> — виконано; "
        "<b>75–100%</b> — частково; <b>«х»</b> — не настав час; інакше — не виконано."
        "</div>",
        unsafe_allow_html=True
    )
    with st.expander("🧮 Формули цього режиму (реальні + простими словами)"):
        render_formula_box("РВ (СЦ, Завдання) — 3 формули", FORMULA_RV_GOALS)
    if len(years) == 1:
        _render_rv_goals_year(strat_df, monitoring_df, years[0])
    else:
        ytabs = st.tabs([f"{y} рік" for y in years])
        for tab, y in zip(ytabs, years):
            with tab:
                _render_rv_goals_year(strat_df, monitoring_df, y)
    st.markdown('</div>', unsafe_allow_html=True)


# ============================================================
# РЕЖИМ «МіО цілі/завдання» — РЕНДЕР
# ============================================================

_MIO_GT_CSS = """
<style>
.mgt-score { display:inline-flex; align-items:center; gap:5px; font-weight:800;
  font-variant-numeric:tabular-nums; padding:3px 9px; border-radius:999px;
  font-size:12px; border:1px solid transparent; white-space:nowrap; }
.mgt-score.s-green { background:#E4F5EC; color:#0C713A; border-color:#1E9E57; }
.mgt-score.s-amber { background:#FDF3D8; color:#8A6400; border-color:#FDF3D8; }
.mgt-score.s-red   { background:#FBE5E5; color:#DC4A4A; border-color:#DC4A4A; }
.mgt-score.s-dark  { background:#ecedf2; color:#61708A; border-color:#DCE4F0; }
.mgt-score.s-done  { background:#E4F5EC; color:#0C713A; border-color:#1E9E57; }
.mgt-score.s-na    { background:transparent; color:#8A96A8; border:none; font-weight:700; }
.mgt-chg { font-weight:700; font-variant-numeric:tabular-nums; color:#132238; }
.mgt-chg.up   { color:#0C713A; }
.mgt-chg.down { color:#DC4A4A; }
.mgt-chg.na   { color:#8A96A8; font-weight:600; }
.mio-table td.mgt-plan { font-weight:800; color:#032A63; background:#F7F9FC;
  font-variant-numeric:tabular-nums; }
.mio-table thead .grp-fact { background:#EAF1FF; color:#61708A; }
.mgt-legend { display:flex; flex-wrap:wrap; gap:14px; margin:4px 0 12px;
  font-size:12px; color:#61708A; }
.mgt-legend span b { font-weight:800; }
.mgt-tag-goal { background:#eaf1ff; color:#005BBB; border:1px solid #BFD3F2; }
.mgt-tag-task { background:#f3eefc; color:#6d28d9; border:1px solid #ddc9f7; }
</style>
"""


def _mio_gt_fmt_pct(val):
    if isinstance(val, (int, float)):
        return f"{val:.1f}".rstrip("0").rstrip(".") + "%"
    return ""


def _mio_gt_score_cell(val):
    """Комірка «Оцінка прогресу, %» зі світлофором (≥90/≥50/≥20)."""
    if isinstance(val, (int, float)):
        if val >= 90:   cls, dot = "s-green", "🟢"
        elif val >= 50: cls, dot = "s-amber", "🟡"
        elif val >= 20: cls, dot = "s-red", "🔴"
        else:           cls, dot = "s-dark", "⚫"
        return f'<td><span class="mgt-score {cls}">{dot} {val:.2f}%</span></td>'
    if val == "Виконується":
        return '<td><span class="mgt-score s-done">🟢 Виконується</span></td>'
    if val == "х":
        return '<td><span class="mgt-score s-dark" title="Дані відсутні / не настав час">х</span></td>'
    return f'<td><span class="mgt-score s-na">{_esc(val) or "·"}</span></td>'


def _mio_gt_change_cell(val):
    """Комірка «Зміна до попереднього року, %»."""
    if isinstance(val, (int, float)):
        cls = "up" if val > 100 else ("down" if val < 100 else "")
        return f'<td><span class="mgt-chg {cls}">{val:.2f}%</span></td>'
    if val == "х":
        return '<td><span class="mgt-chg na">х</span></td>'
    return '<td><span class="mgt-chg na">·</span></td>'


def _mio_gt_fact_cell(val):
    t = raw_value(val)
    if not t or t.lower() in ("nan", "none"):
        return '<td class="m-fact m-empty">·</td>'
    return f'<td class="m-fact">{_esc(t)}</td>'


def _mio_gt_anchor_cell(row):
    code = _esc(row["Код"])
    owner = _esc(row["Власник"])
    indicator = _esc(row["Індикатор"])
    unit = _esc(row["Од. виміру"])
    is_goal = row["Рівень"] == "goal"
    badge_cls = "mgt-tag-goal" if is_goal else "mgt-tag-task"
    badge = "Ціль" if is_goal else "Завд."
    tags = f'<span class="tag {badge_cls}" title="{owner}">{badge} {code}</span>'
    if unit:
        tags += f'<span class="tag tag-unit" title="Одиниця виміру">{unit}</span>'
    owner_html = f'<div class="m-name" title="{owner}">{owner}</div>' if owner else ""
    return (
        '<td class="m-anchor">'
        f'<div class="m-codeline"><span class="m-code">{code}</span>{tags}</div>'
        f'{owner_html}'
        f'<div class="m-ind" title="{indicator}">{indicator}</div>'
        '</td>'
    )


def _build_mio_gt_table_html(df, years):
    yrs = [y for y in _MIO_GT_YEARS if y in years] or [_MIO_GT_YEARS[0]]

    grp = ('<tr class="grp">'
           '<th class="m-anchor sticky-h" rowspan="2">Ціль / Завдання · показник</th>'
           '<th colspan="3" class="grp-fact">Факт (звітні роки)</th>')
    sub = ('<tr class="sub">'
           '<th class="sub-f">2021</th><th class="sub-f">2024</th><th class="sub-f">2025</th>')
    for y in yrs:
        colspan = 5 if y == 2028 else 3
        grp += f'<th colspan="{colspan}" class="grp-year">{y}</th>'
        sub += ('<th class="sub-f sub-year">Факт</th>'
                '<th class="sub-s sub-year">Зміна, %</th>'
                '<th class="sub-s sub-year">Оцінка, %</th>')
        if y == 2028:
            sub += '<th>Факт / орієнтир, %</th><th>Відхилення</th>'
    grp += '<th rowspan="2" class="grp-plan">Орієнтир 2028</th><th rowspan="2" class="grp-plan">Орієнтир 2034</th></tr>'
    sub += '</tr>'

    head = f'<div class="mio-tablewrap"><table class="mio-table"><thead>{grp}{sub}</thead><tbody>'

    body = []
    for _, r in df.iterrows():
        tr_cls = "rv-goal-row" if r["Рівень"] == "goal" else "rv-task-row"
        cells = _mio_gt_anchor_cell(r)
        cells += _mio_gt_fact_cell(r["Факт 2021"])
        cells += _mio_gt_fact_cell(r["Факт 2024"])
        cells += _mio_gt_fact_cell(r["Факт 2025"])
        for y in yrs:
            cells += _mio_gt_fact_cell(r[f"Факт {y}"])
            cells += _mio_gt_change_cell(r[f"Зміна {y}"])
            cells += _mio_gt_score_cell(r[f"Оцінка {y}"])
            if y == 2028:
                cells += _mio_gt_change_cell(r["Факт/ціль 2028, %"])
                cells += _mio_gt_fact_cell(r["Відхилення 2028"])
        cells += f'<td class="mgt-plan">{_esc(r["Ціль 2028"])}</td><td class="mgt-plan">{_esc(r["Ціль 2034"])}</td>'
        body.append(f'<tr class="{tr_cls}">{cells}</tr>')

    return head + "".join(body) + "</tbody></table></div>"


def render_mode_mio_gt(strat_df, monitoring_df, years):
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-title">МіО цілі/завдання · моніторинг та оцінка індикаторів</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        "<div style='font-size:13px;color:#61708A;margin-bottom:8px;line-height:1.5;'>"
        "Для кожного показника цілі/завдання — звітні факти (2021/2024/2025), факт за "
        "роки 2026–2029 (з погоджених подань), <b>зміна до попереднього року</b> та "
        "<b>оцінка прогресу у досягненні цільового орієнтиру на кінець 2028</b>. "
        "У розрахунку враховано напрям зміни та тип показника.</div>",
        unsafe_allow_html=True
    )
    with st.expander("🧮 Формули цього режиму (реальні + простими словами)"):
        render_formula_box(
            "Зміна і прогрес індикаторів",
            FORMULA_MIO_GT,
            note="Пороги прогресу: 20%, 50% і 90%. Орієнтир 2034 року наведено довідково.",
        )
    st.markdown(_MIO_GT_CSS, unsafe_allow_html=True)

    df = build_mio_goals_tasks_table(strat_df, monitoring_df)
    if df.empty:
        st.info("Немає цілей/завдань з показниками для відображення.")
        st.markdown('</div>', unsafe_allow_html=True)
        return

    goals_df = df[df["Рівень"] == "goal"]
    tasks_df = df[df["Рівень"] == "task"]
    n_goals = goals_df["Код"].nunique()
    n_tasks = tasks_df["Код"].nunique()
    primary = sorted([y for y in _MIO_GT_YEARS if y in years]) or [_MIO_GT_YEARS[0]]
    py = primary[0]
    nums = [v for v in df[f"Оцінка {py}"] if isinstance(v, (int, float))]
    avg = sum(nums) / len(nums) if nums else None
    avg_lbl = f"{avg:.2f}%" if avg is not None else "—"

    st.markdown(
        '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:6px 0 12px;">'
        + kpi_card("Стратегічних цілей", n_goals, "blue")
        + kpi_card("Завдань", n_tasks, "teal")
        + kpi_card("Показників усього", len(df), "gray")
        + kpi_card(f"Середня оцінка · {py}", avg_lbl, "green")
        + '</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="mgt-legend">'
        '<span><b>🟢 ≥ 90%</b> — на шляху досягнення</span>'
        '<span><b>🟡 50–89%</b> — потребує прискорення</span>'
        '<span><b>🔴 20–49%</b> — потребує суттєвого прискорення</span>'
        '<span><b>⚫ &lt; 20%</b> — недосяжне за такої динаміки</span>'
        '<span><b>х</b> — дані відсутні / не настав час</span>'
        '</div>',
        unsafe_allow_html=True
    )

    st.markdown(_build_mio_gt_table_html(df, primary), unsafe_allow_html=True)

    # ── Експорт ──
    csv = df.copy()
    for y in _MIO_GT_YEARS:
        csv[f"Зміна {y}"] = csv[f"Зміна {y}"].map(
            lambda v: _mio_gt_fmt_pct(v) if isinstance(v, (int, float)) else v)
        csv[f"Оцінка {y}"] = csv[f"Оцінка {y}"].map(
            lambda v: _mio_gt_fmt_pct(v) if isinstance(v, (int, float)) else v)
    csv["Рівень"] = csv["Рівень"].map({"goal": "Стратегічна ціль", "task": "Завдання"})
    st.download_button(
        "⬇️ Завантажити таблицю «МіО цілі/завдання» (CSV)",
        data=csv.to_csv(index=False).encode("utf-8-sig"),
        file_name="МіО_цілі_завдання.csv",
        mime="text/csv",
        key="mio_gt_dl",
    )

    st.markdown('</div>', unsafe_allow_html=True)


# ============================================================
# РЕЖИМ «Інт_Оцінка» — ІНТЕГРАЛЬНА ОЦІНКА ВИКОНАННЯ ЦІЛЕЙ
# ============================================================
# Точне відтворення аркуша «Інт_Оцінка» моделі. Один рядок = один показник
# цілі/завдання (та сама зернистість, що й «МіО_цілі_завдан»), згрупований у
def _int_fmt_pct(val):
    if _int_is_num(val):
        return f"{val:.2f}%"
    return ""


def _int_level(val):
    """Світлофор інтеграла: ≥80 🟢 · 50–79 🟡 · 20–49 🔴 · <20 ⚫."""
    if val >= 80:   return "s-green", "🟢"
    if val >= 50:   return "s-amber", "🟡"
    if val >= 20:   return "s-red", "🔴"
    return "s-dark", "⚫"


def _int_fact_cell(val):
    t = raw_value(val)
    if not t or t.lower() in ("nan", "none"):
        return '<td class="int-fact int-empty">·</td>'
    return f'<td class="int-fact">{_esc(t)}</td>'


def _int_h_cell(val):
    """Комірка «Оцінка прогресу, %» (Excel H). 0/текст → «х»."""
    hv = _int_h_value(val)
    if hv is not None:
        cls, dot = _int_level(hv)
        return f'<td><span class="int-pill {cls}">{dot} {hv:.2f}%</span></td>'
    return '<td><span class="int-pill s-na" title="Дані відсутні">х</span></td>'


def _int_comp_cell(val, css):
    """Комірка компонента (заходи/завдання/прогрес цілі) — без світлофора."""
    if _int_is_num(val):
        return f'<td><span class="int-comp {css}">{val:.2f}%</span></td>'
    return '<td><span class="int-comp int-na">·</span></td>'


def _int_integral_cell(val):
    if _int_is_num(val):
        cls, dot = _int_level(val)
        return f'<td class="int-final-td"><span class="int-final {cls}">{dot} {val:.2f}%</span></td>'
    return f'<td class="int-final-td"><span class="int-final int-na">{_esc(val) or "·"}</span></td>'


def _int_anchor_cell(row):
    code = _esc(row["Код"])
    owner = _esc(row["Власник"])
    indicator = _esc(row["Індикатор"])
    unit = _esc(row["Од. виміру"])
    is_goal = row["Рівень"] == "goal"
    badge_cls = "mgt-tag-goal" if is_goal else "mgt-tag-task"
    badge = "Ціль" if is_goal else "Завд."
    tags = f'<span class="tag {badge_cls}" title="{owner}">{badge} {code}</span>'
    if unit:
        tags += f'<span class="tag tag-unit" title="Одиниця виміру">{unit}</span>'
    owner_html = f'<div class="m-name" title="{owner}">{owner}</div>' if owner else ""
    return (
        '<td class="m-anchor">'
        f'<div class="m-codeline"><span class="m-code">{code}</span>{tags}</div>'
        f'{owner_html}'
        f'<div class="m-ind" title="{indicator}">{indicator}</div>'
        '</td>'
    )


_INT_CSS = """
<style>
.int-pill { display:inline-flex; align-items:center; gap:5px; font-weight:800;
  font-variant-numeric:tabular-nums; padding:3px 9px; border-radius:999px;
  font-size:12px; border:1px solid transparent; white-space:nowrap; }
.int-pill.s-green { background:#E4F5EC; color:#0C713A; border-color:#1E9E57; }
.int-pill.s-amber { background:#FDF3D8; color:#8A6400; border-color:#FDF3D8; }
.int-pill.s-red   { background:#FBE5E5; color:#DC4A4A; border-color:#DC4A4A; }
.int-pill.s-dark  { background:#ecedf2; color:#61708A; border-color:#DCE4F0; }
.int-pill.s-na    { background:transparent; color:#8A96A8; border:none; font-weight:700; }
.int-comp { font-weight:700; font-variant-numeric:tabular-nums; font-size:12px;
  padding:2px 7px; border-radius:6px; white-space:nowrap; }
.int-comp.c-i { color:#005BBB; background:#EAF1FF; }
.int-comp.c-j { color:#6d28d9; background:#f5eefd; }
.int-comp.c-k { color:#0C713A; background:#E4F5EC; }
.int-comp.int-na { color:#8A96A8; background:transparent; font-weight:600; }
.int-final { display:inline-flex; align-items:center; gap:5px; font-weight:900;
  font-variant-numeric:tabular-nums; padding:4px 11px; border-radius:999px;
  font-size:13px; border:1px solid transparent; white-space:nowrap; }
.int-final.s-green { background:#E4F5EC; color:#0C713A; border-color:#1E9E57; }
.int-final.s-amber { background:#FDF3D8; color:#8A6400; border-color:#F4B400; }
.int-final.s-red   { background:#FBE5E5; color:#DC4A4A; border-color:#DC4A4A; }
.int-final.s-dark  { background:#DCE4F0; color:#61708A; border-color:#DCE4F0; }
.int-final.int-na  { background:transparent; color:#8A96A8; border:none; }
.mio-table td.int-fact { font-variant-numeric:tabular-nums; font-weight:700; color:#132238; }
.mio-table td.int-empty { color:#DCE4F0; font-weight:600; }
.mio-table td.int-final-td { background:#F7F9FC; }
.mio-table thead .grp-int { background:#032A63; color:#fff; }
.mio-table thead .sub-int { background:#EAF1FF; color:#61708A; font-size:10.5px; }
.mio-table thead .sub-int.col-final { background:#DCE4F0; font-weight:800; color:#032A63; }
.int-weights { display:flex; flex-wrap:wrap; gap:14px; margin:4px 0 12px;
  font-size:12px; color:#61708A; }
.int-weights b { font-weight:800; }
.int-formula { font-size:12.5px; color:#032A63; background:#EAF1FF; border:1px solid #BFD3F2;
  border-radius:8px; padding:8px 12px; margin:2px 0 12px; font-variant-numeric:tabular-nums; }
</style>
"""


def _build_int_table_html(rows_df, years):
    yrs = [y for y in _MIO_GT_YEARS if y in years] or [_MIO_GT_YEARS[0]]

    grp = ('<tr class="grp">'
           '<th class="m-anchor sticky-h" rowspan="2">Ціль / Завдання · показник</th>')
    sub = '<tr class="sub">'
    for y in yrs:
        grp += f'<th colspan="6" class="grp-int">{y} рік</th>'
        sub += ('<th class="sub-int">Факт</th>'
                '<th class="sub-int">Прогрес,&nbsp;%</th>'
                '<th class="sub-int">Заходи 20%</th>'
                '<th class="sub-int">Завдання 30%</th>'
                '<th class="sub-int">Прогрес&nbsp;Цілі 50%</th>'
                '<th class="sub-int col-final">ІНТЕГРАЛ</th>')
    grp += '</tr>'
    sub += '</tr>'

    head = f'<div class="mio-tablewrap"><table class="mio-table"><thead>{grp}{sub}</thead><tbody>'

    body = []
    for _, r in rows_df.iterrows():
        tr_cls = "rv-goal-row" if r["Рівень"] == "goal" else "rv-task-row"
        cells = _int_anchor_cell(r)
        for y in yrs:
            cells += _int_fact_cell(r[f"fact_{y}"])
            cells += _int_h_cell(r[f"h_{y}"])
            cells += _int_comp_cell(r[f"i_{y}"], "c-i")
            cells += _int_comp_cell(r[f"j_{y}"], "c-j")
            cells += _int_comp_cell(r[f"k_{y}"], "c-k")
            cells += _int_integral_cell(r[f"int_{y}"])
        body.append(f'<tr class="{tr_cls}">{cells}</tr>')

    return head + "".join(body) + "</tbody></table></div>"


def render_mode_integral(strat_df, monitoring_df, years):
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-title">Інт_Оцінка · інтегральна оцінка виконання цілей стратплану</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        "<div style='font-size:13px;color:#61708A;margin-bottom:8px;line-height:1.5;'>"
        "Зважена оцінка <b>20/30/50</b>, що зводить три попередні режими докупи на рівні "
        "<b>стратегічної цілі</b>. Кожен рядок — показник цілі/завдання; надблок — рік. "
        "<b>Факт</b> і <b>оцінка прогресу</b> підтягуються з «<b>МіО цілі/завдання</b>», "
        "<b>оцінка виконання заходів</b> — з «<b>РВ (СЦ, Завдання)</b>» (бал за РІК). "
        "Компоненти стоять на рядку-якорі відповідного рівня; інтеграл — лише на цілі."
        "</div>",
        unsafe_allow_html=True
    )
    st.markdown(_MIO_GT_CSS, unsafe_allow_html=True)
    st.markdown(_INT_CSS, unsafe_allow_html=True)
    st.markdown(
        '<div class="int-formula">Інтегральна оцінка цілі = '
        '<b>0.20</b>·(зведена оцінка виконання заходів) + '
        '<b>0.30</b>·(середня оцінка виконання завдань по індикаторах) + '
        '<b>0.50</b>·(оцінка прогресу по індикаторах цілі)</div>',
        unsafe_allow_html=True
    )
    with st.expander("🧮 Формули цього режиму (реальні + простими словами)"):
        render_formula_box(
            "Інтегральна оцінка та її складові",
            FORMULA_INTEGRAL,
            note="Якщо хоча б однієї складової бракує, інтегральна оцінка має позначку «х».",
        )

    rows_df, goals_df = build_integral_table(strat_df, monitoring_df)
    if rows_df.empty:
        st.info("Немає цілей/завдань з показниками для інтегральної оцінки.")
        st.markdown('</div>', unsafe_allow_html=True)
        return

    primary = sorted([y for y in _MIO_GT_YEARS if y in years]) or [_MIO_GT_YEARS[0]]
    py = primary[0]
    n_goals = goals_df["Код"].nunique()
    n_tasks = rows_df[rows_df["Рівень"] == "task"]["Код"].nunique()
    int_vals = [v for v in goals_df[f"Інтеграл {py}"] if _int_is_num(v)]
    avg_int = sum(int_vals) / len(int_vals) if int_vals else None
    on_track = sum(1 for v in int_vals if v >= 80)

    st.markdown(
        '<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:6px 0 12px;">'
        + kpi_card("Стратегічних цілей", n_goals, "blue")
        + kpi_card("Завдань", n_tasks, "teal")
        + kpi_card(f"Середній інтеграл · {py}",
                   _int_fmt_pct(avg_int) if avg_int is not None else "—", "green")
        + kpi_card(f"Цілей 🟢 ≥80% · {py}", f"{on_track} / {n_goals}", "gray")
        + '</div>',
        unsafe_allow_html=True
    )

    st.markdown(
        '<div class="int-weights">'
        '<span><b>Факт</b> — фактичне значення показника (з МіО)</span>'
        '<span><b>Прогрес, %</b> — оцінка прогресу у досягненні (порожня оцінка → «х»)</span>'
        '<span><b>🟢 ≥80%</b> · <b>🟡 50–79%</b> · <b>🔴 20–49%</b> · <b>⚫ &lt;20%</b></span>'
        '</div>',
        unsafe_allow_html=True
    )

    st.markdown(_build_int_table_html(rows_df, primary), unsafe_allow_html=True)

    # ── Підсумок по цілях (компактно, для всіх обраних років) ──
    with st.expander("📊 Підсумок по стратегічних цілях (інтеграл і компоненти)", expanded=False):
        view = goals_df.copy()
        cols = ["Код", "Ціль"]
        for y in primary:
            for pref in (f"Заходи {y}", f"Завдання {y}", f"Прогрес {y}", f"Інтеграл {y}"):
                view[pref] = view[pref].map(lambda v: _int_fmt_pct(v) if _int_is_num(v) else raw_value(v) or "х")
                cols.append(pref)
        render_readonly_table(view[cols])

    # ── Експорт ──
    csv = rows_df.copy()
    for y in _MIO_GT_YEARS:
        for pref in (f"h_{y}", f"i_{y}", f"j_{y}", f"k_{y}", f"int_{y}"):
            csv[pref] = csv[pref].map(lambda v: _int_fmt_pct(v) if _int_is_num(v) else raw_value(v))
    csv["Рівень"] = csv["Рівень"].map({"goal": "Стратегічна ціль", "task": "Завдання"})
    csv = csv.drop(columns=["is_goal_anchor", "is_task_anchor"])
    rename = {}
    for y in _MIO_GT_YEARS:
        rename.update({
            f"fact_{y}": f"Факт {y}", f"h_{y}": f"Прогрес {y}, %",
            f"i_{y}": f"Заходи {y} (20%)", f"j_{y}": f"Завдання {y} (30%)",
            f"k_{y}": f"Прогрес цілі {y} (50%)", f"int_{y}": f"ІНТЕГРАЛ {y}",
        })
    csv = csv.rename(columns=rename)
    st.download_button(
        "⬇️ Завантажити «Інт_Оцінка» (CSV)",
        data=csv.to_csv(index=False).encode("utf-8-sig"),
        file_name="Інтегральна_оцінка.csv",
        mime="text/csv",
        key="int_dl",
    )

    st.markdown('</div>', unsafe_allow_html=True)


# ============================================================
# РЕЖИМ «МіО Фінансування» — ФІНАНСОВЕ ВИКОНАННЯ ЗАХОДІВ
# ============================================================
# Відтворює методику аркуша «МіО Фінансування» еталонної моделі:
# шапка «Державний бюджет України» → КПКВК + по три річні блоки
@st.cache_data(show_spinner=False, ttl=300)
def load_financing_data():
    return load_financing_index()


def _fin_bln_cell(val):
    """Сума у млрд грн (3 знаки) або прочерк."""
    if isinstance(val, (int, float)):
        txt = f"{val:.3f}".rstrip("0").rstrip(".").replace(".", ",")
        return f'<td class="m-fact" style="text-align:right;font-variant-numeric:tabular-nums;">{txt}</td>'
    return '<td class="m-fact m-empty" style="text-align:right;">·</td>'


def _fin_text_cell(val, align="left"):
    t = raw_value(val)
    if not t:
        return '<td class="m-fact m-empty">·</td>'
    return f'<td class="m-fact" style="text-align:{align};">{_esc(t)}</td>'


def _fin_pct_cell(val):
    """Відсоток фінансового виконання — прогрес-бар (формат «0%»)."""
    if isinstance(val, (int, float)):
        if val >= 100:
            cls = "done"
        elif val >= 75:
            cls = "partial"
        else:
            cls = "notdone"
        width = max(2, min(100, val))
        label = f"{val:.1f}".replace(".0", "").replace(".", ",") + "%"
        return (
            '<td class="m-ratio">'
            f'<div class="rbar {cls}"><div class="rfill" style="width:{width:.0f}%;"></div>'
            f'<span class="rlabel">{label}</span></div></td>'
        )
    return '<td class="m-ratio"><span class="m-empty">·</span></td>'


def _fin_state_cell(val):
    """Стан виконання заходу, % (фізичний) — той самий вигляд, що Факт/План."""
    return _ratio_cell_html(val)


def _fin_elast_cell(val):
    """
    Коефіцієнт еластичності (% виконання фін. / стан виконання, %).
    Колір: ~1 — збалансовано (зелений), >1 — витрат більше за результат
    (жовтий/червоний), <1 — результат випереджає витрати (синій).
    """
    if not isinstance(val, (int, float)):
        return '<td class="m-st"><span class="m-empty" title="Недостатньо даних (немає фін. виконання або стан = 0)">·</span></td>'
    if 0.9 <= val <= 1.1:
        cls = "done"
    elif val < 0.9:
        cls = "notyet"          # синій: результат випереджає витрати
    elif val <= 1.5:
        cls = "partial"         # жовтий: помірний перевитрат на результат
    else:
        cls = "notdone"         # червоний: витрат значно більше за результат
    txt = f"{val:.2f}".replace(".", ",")
    return (f'<td class="m-st"><span class="tchip {cls}" '
            f'title="% фін. виконання ÷ стан виконання заходу, %">{txt}</span></td>')


def _build_financing_table_html(df):
    """Збирає HTML таблиці режиму «МіО Фінансування»."""
    head = """
    <div class="mio-tablewrap">
    <table class="mio-table">
      <thead>
        <tr class="grp">
          <th class="m-anchor sticky-h" rowspan="2">Захід</th>
          <th rowspan="2">КПКВК</th>
          <th rowspan="2">Інше джерело<br>фінансування</th>
          <th colspan="3" class="grp-q">Фінансування</th>
          <th rowspan="2" class="grp-year">Стан виконання<br>заходу, %</th>
          <th rowspan="2" class="grp-plan">Коефіцієнт<br>еластичності</th>
        </tr>
        <tr class="sub">
          <th class="sub-s">План, млрд грн</th>
          <th class="sub-s">Факт, млрд грн</th>
          <th class="sub-s">% виконання</th>
        </tr>
      </thead>
      <tbody>
    """
    rows = []
    for _, r in df.iterrows():
        cells = (
            _measure_anchor_html(r)
            + _fin_text_cell(r["КПКВК"], align="center")
            + _fin_text_cell(r["Інше джерело фінансування"])
            + _fin_bln_cell(r["План, млрд грн"])
            + _fin_bln_cell(r["Факт, млрд грн"])
            + _fin_pct_cell(r["% виконання"])
            + _fin_state_cell(r["Стан виконання заходу, %"])
            + _fin_elast_cell(r["Коефіцієнт еластичності"])
        )
        rows.append(f"<tr>{cells}</tr>")
    tail = "</tbody></table></div>"
    return head + "".join(rows) + tail


def _render_financing_year(strat_df, monitoring_df, fin_index, year):
    df_full = build_financing_table(strat_df, monitoring_df, fin_index, year)
    n_measures_all = int((strat_df["object_type"] == "measure").sum()) if strat_df is not None else 0
    if df_full.empty:
        st.info(
            f"Жоден із {n_measures_all} заходів не має фінансування "
            "(ні за держбюджетом — КПКВК/план, ні за іншим джерелом). "
            "Показувати нічого."
        )
        return

    has_plan = df_full["План, млрд грн"].notna().any()
    has_fact = df_full["Факт, млрд грн"].notna().any()
    st.caption(
        f"💰 Показано лише заходи з фінансуванням: {len(df_full)} із {n_measures_all}. "
        "Заходи без бюджету (держбюджет або інше джерело) приховано."
    )

    # ── KPI ──
    n_total = len(df_full)
    plan_sum, fact_sum, fin_pct_total = summarize_financing(df_full)
    elast_vals = [v for v in df_full["Коефіцієнт еластичності"] if isinstance(v, (int, float))]
    elast_avg = sum(elast_vals) / len(elast_vals) if elast_vals else None

    kpis = "".join([
        kpi_card("Усього заходів", n_total, "gray"),
        kpi_card("План, млрд грн", f"{plan_sum:.2f}".replace(".", ",") if plan_sum is not None else "—", "blue"),
        kpi_card("Факт, млрд грн", f"{fact_sum:.2f}".replace(".", ",") if fact_sum is not None else "—", "green"),
        kpi_card("% виконання (фін.)",
                 f"{fin_pct_total:.2f}%".replace(".", ",") if fin_pct_total is not None else "—",
                 "yellow"),
        kpi_card("Сер. коеф. еластичності",
                 f"{elast_avg:.2f}".replace(".", ",") if elast_avg is not None else "—",
                 "gray"),
    ])
    st.markdown(
        f'<div class="kpi-grid" style="grid-template-columns:repeat(5,1fr);">{kpis}</div>',
        unsafe_allow_html=True
    )

    if not has_fact:
        st.warning(
            "⚠️ Фактичних бюджетних значень не знайдено. План, КПКВК і стан виконання "
            "вже відображаються (з даних app), але **% виконання** та **К еластичності** "
            "не рахуються без факту. Додайте файл **«БП під моніторинг СП.xlsx»** поряд "
            "із застосунком. Очікувані колонки (довгий формат): `Код заходу`, `Рік`, "
            "`Факт (млрд грн)`; або широкий формат: `Код заходу`, `Факт 2026`, "
            "`Факт 2027`, `Факт 2028`, `Факт 2029`."
        )
    elif not has_plan:
        st.info(
            "Планові бюджетні значення відсутні у фінансовому блоці стратегічної матриці."
        )

    # ── Фільтри ──
    goals = ["Усі"] + sorted(
        [g for g in df_full["Стратегічна ціль"].unique() if raw_value(g)],
        key=code_sort_key
    )
    fcol = st.columns([3, 2.4, 2.6], gap="medium")
    with fcol[0]:
        query = st.text_input(
            "Пошук", placeholder="🔎 код, назва заходу, КПКВК…",
            key=f"fin_q_{year}", label_visibility="collapsed"
        )
    with fcol[1]:
        only_fin = st.checkbox(
            "Лише з бюджетними даними", value=False, key=f"fin_only_{year}"
        )
    with fcol[2]:
        goal_sel = st.selectbox(
            "Стратегічна ціль", goals, key=f"fin_goal_{year}",
            label_visibility="collapsed"
        )

    df = df_full.copy()
    if query.strip():
        q = query.strip().lower()
        mask = (
            df["Захід"].astype(str).str.lower().str.contains(q, regex=False)
            | df["Назва заходу"].astype(str).str.lower().str.contains(q, regex=False)
            | df["КПКВК"].astype(str).str.lower().str.contains(q, regex=False)
        )
        df = df[mask]
    if only_fin:
        df = df[df["План, млрд грн"].notna() | df["Факт, млрд грн"].notna()]
    if goal_sel and goal_sel != "Усі":
        df = df[df["Стратегічна ціль"] == goal_sel]

    # ── Легенда коефіцієнта еластичності + лічильник ──
    st.markdown(f"""
    <div class="mio-legend">
        <span class="mio-chip done"><span class="dot"></span>Еластичність ≈ 1 (фінансування ∝ результату)</span>
        <span class="mio-chip notyet"><span class="dot"></span>&lt; 0,9 (результат випереджає витрати)</span>
        <span class="mio-chip partial"><span class="dot"></span>1–1,5 (помірний перевитрат)</span>
        <span class="mio-chip notdone"><span class="dot"></span>&gt; 1,5 (витрат значно більше за результат)</span>
        <span style="margin-left:auto;font-size:12px;color:#61708A;font-weight:700;align-self:center;">
            Показано {len(df)} із {n_total}
        </span>
    </div>
    """, unsafe_allow_html=True)

    if df.empty:
        st.info("За обраними фільтрами заходів не знайдено.")
    else:
        st.markdown(_build_financing_table_html(df), unsafe_allow_html=True)

    # ── Експорт ──
    csv = df_full.copy()
    csv["% виконання"] = csv["% виконання"].map(
        lambda v: f"{v:.1f}".replace(".", ",") + "%" if isinstance(v, (int, float)) else ""
    )
    csv["Стан виконання заходу, %"] = csv["Стан виконання заходу, %"].map(
        lambda v: f"{v:.1f}".replace(".", ",") + "%" if isinstance(v, (int, float)) else str(v)
    )
    csv["Коефіцієнт еластичності"] = csv["Коефіцієнт еластичності"].map(
        lambda v: f"{v:.2f}".replace(".", ",") if isinstance(v, (int, float)) else ""
    )
    csv = csv[["Захід", "Назва заходу", "КПКВК", "Інше джерело фінансування",
               "План, млрд грн", "Факт, млрд грн", "% виконання",
               "Стан виконання заходу, %", "Коефіцієнт еластичності"]]
    st.download_button(
        f"⬇️ Завантажити фінансування за {year} рік (CSV)",
        data=csv.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"МіО_Фінансування_{year}.csv",
        mime="text/csv",
        key=f"fin_dl_{year}",
    )


def render_mode_financing(strat_df, monitoring_df, years):
    st.markdown('<div class="section-card">', unsafe_allow_html=True)
    st.markdown(
        '<div class="section-title">МіО Фінансування · фінансове виконання заходів</div>',
        unsafe_allow_html=True
    )
    st.markdown(
        "<div style='font-size:13px;color:#61708A;margin-bottom:8px;line-height:1.5;'>"
        "До кожного року — бюджетний розріз заходів за методикою аркуша "
        "«МіО Фінансування»: <b>КПКВК</b>, <b>інше джерело фінансування</b>, "
        "<b>План</b> і <b>Факт</b> у млрд грн. "
        "<b>% виконання</b> = Факт ÷ План. "
        "<b>Стан виконання заходу, %</b> — бал виконання заходу за РІК із режиму "
        "«РВ (Заходи)». "
        "<b>Коефіцієнт еластичності</b> = % виконання ÷ Стан виконання заходу "
        "(≈1 — фінансування пропорційне результату). "
        "<b>План</b>, КПКВК та джерело беруться з даних app (Страт_матриця), "
        "<b>Факт</b> — з окремого файлу <b>«БП під моніторинг СП.xlsx»</b>."
        "</div>",
        unsafe_allow_html=True
    )
    with st.expander("🧮 Формули цього режиму (реальні + простими словами)"):
        render_formula_box("МіО Фінансування — 3 формули", FORMULA_FINANCING)
    fin_index = load_financing_data()
    if len(years) == 1:
        _render_financing_year(strat_df, monitoring_df, fin_index, years[0])
    else:
        ytabs = st.tabs([f"{y} рік" for y in years])
        for tab, y in zip(ytabs, years):
            with tab:
                _render_financing_year(strat_df, monitoring_df, fin_index, y)
    st.markdown('</div>', unsafe_allow_html=True)


_INFOGR_CSS = """
<style>
.infogr-header { background:#032A63; border-bottom:4px solid #F4B400;
  border-radius:10px 10px 0 0; padding:14px 22px; display:flex; justify-content:space-between;
  align-items:center; gap:16px; }
.infogr-header .ih-title { color:#fff; font-size:13px; font-weight:800; line-height:1.45; }
.infogr-header .ih-subtitle { color:#F4B400; font-size:13px; font-weight:800; white-space:nowrap; }
.infogr-planned-wrap { display:flex; align-items:center; gap:22px; background:#fff;
  border:1px solid #DCE4F0; border-top:none; border-radius:0 0 10px 10px; padding:18px 22px; }
.ip-icon { font-size:42px; line-height:1; }
.infogr-planned-label { font-weight:800; color:#132238; font-size:13px; white-space:nowrap; }
.ip-bars { flex:2; display:flex; flex-direction:column; gap:7px; min-width:0; }
.ip-row { display:flex; align-items:center; gap:8px; }
.ip-label { width:74px; font-size:11px; font-weight:800; color:#61708A; text-align:right; flex-shrink:0; }
.ip-bar { height:28px; border-radius:4px; display:flex; align-items:center; justify-content:flex-end;
  padding-right:12px; color:#fff; font-weight:900; font-size:16px; }
.infogr-stat { text-align:center; flex-shrink:0; min-width:90px; }
.infogr-stat .is-icon { font-size:36px; line-height:1; }
.infogr-stat .is-val { font-size:19px; font-weight:900; color:#132238; margin-top:2px; }
.infogr-stat .is-lbl { font-size:10.5px; font-weight:800; color:#61708A; letter-spacing:.2px; }
.infogr-year-wrap { text-align:right; flex-shrink:0; }
.infogr-year-wrap .iy-lbl { font-size:11px; font-weight:800; color:#61708A; margin-bottom:2px; }
.infogr-donut-title { font-weight:800; font-size:12.5px; color:#132238; text-align:center;
  text-transform:uppercase; margin-bottom:2px; }
.infogr-target-mark { text-align:center; font-size:11px; font-weight:800; color:#132238;
  border-top:2px solid #132238; padding-top:4px; margin-top:46px; }
.infogr-radar-title { font-weight:800; font-size:13px; color:#132238; text-transform:uppercase; }
.infogr-radar-sub { font-size:11px; font-weight:800; color:#8A6400; }
.infogr-axis-row { display:flex; align-items:center; gap:8px; margin-bottom:5px; }
.infogr-axis-label { width:42px; font-size:11px; font-weight:800; color:#61708A; flex-shrink:0; }
.infogr-axis-pct { width:50px; font-size:11.5px; font-weight:800; flex-shrink:0; }
.infogr-axis-bar-bg { flex:1; height:9px; background:#F7F9FC; border-radius:5px; position:relative; min-width:0; }
.infogr-axis-bar-fill { height:100%; border-radius:5px; }
.infogr-axis-flag { width:54px; font-size:11px; font-weight:700; color:#61708A; flex-shrink:0; }
.infogr-goal-row { display:grid; grid-template-columns:38px 2.3fr 0.7fr 1.1fr 1.3fr 0.9fr;
  align-items:center; gap:8px; padding:9px 10px; border-bottom:1px solid #DCE4F0; }
.infogr-goal-row.head { font-size:10.5px; font-weight:800; color:#61708A; text-transform:uppercase;
  border-bottom:2px solid #132238; text-align:center; }
.infogr-goal-row.head .igr-name { text-align:left; }
.infogr-goal-icon { font-size:22px; text-align:center; }
.infogr-goal-name { font-weight:800; font-size:12px; color:#132238; }
.infogr-goal-num { text-align:center; font-weight:800; font-size:13.5px; color:#132238; }
.infogr-goal-meas-bar { height:7px; border-radius:4px; background:#DCE4F0; margin-top:3px; }
.infogr-goal-meas-fill { height:100%; border-radius:4px; background:#005BBB; }

/* ── Інфограф_СЦ.З.з ── */
.iz-goaltitle { font-weight:800; font-size:14px; color:#132238; text-transform:uppercase;
  padding:10px 4px 4px; }
.iz-kpi-row { display:flex; align-items:center; gap:26px; background:#fff; border:1px solid #DCE4F0;
  border-radius:0 0 10px 10px; padding:16px 22px; flex-wrap:wrap; }
.iz-kpi { text-align:center; min-width:90px; }
.iz-kpi .kl { font-size:11px; font-weight:800; color:#61708A; }
.iz-kpi .kv { font-size:24px; font-weight:900; color:#132238; }
.iz-ind-table { width:100%; min-width:1100px; table-layout:fixed; border-collapse:collapse; margin-top:0; font-size:13px; }
.iz-ind-table th { position:sticky; top:0; z-index:3; background:#EAF1FF; color:#132238; font-size:13px; font-weight:850;
  padding:9px 10px; text-align:center; border:1px solid #DCE4F0; white-space:normal; overflow-wrap:anywhere; line-height:1.22; }
.iz-ind-table th.iz-left { text-align:center; }
.iz-ind-table td { padding:8px 10px; border:1px solid #DCE4F0; text-align:center; white-space:normal; overflow-wrap:anywhere; line-height:1.32; }
.iz-ind-table td.iz-left { text-align:center; font-weight:600; color:#132238; }
.iz-task-card { background:#fff; border:1px solid #DCE4F0; border-radius:8px; padding:14px;
  margin-bottom:14px; }
.iz-task-title { font-weight:800; font-size:12.5px; color:#032A63; text-transform:uppercase; }
.iz-task-name { font-size:11.5px; color:#61708A; margin-bottom:8px; }
.iz-task-score-bar { height:18px; border-radius:4px; background:#DCE4F0; position:relative;
  margin-bottom:10px; }
.iz-task-score-fill { height:100%; border-radius:4px; display:flex; align-items:center;
  justify-content:flex-end; padding-right:8px; color:#fff; font-weight:800; font-size:11px; }
.iz-status-row { display:flex; justify-content:space-between; gap:6px; flex-wrap:wrap;
  margin-top:6px; font-size:11px; }
.iz-status-chip { padding:3px 8px; border-radius:12px; font-weight:700; white-space:nowrap; }
</style>
"""


def render_mode_infogr_sc(strat_df, monitoring_df, years):
    """Режим «Інфограф СЦ» — зведена візуалізація прогресу за стратегічними цілями.

    Підв'язаний до всіх попередніх режимів: жодних власних обчислень —
    лише агрегація вже готових даних з build_integral_table (Інтеграл),
    build_rv_measures_table (стан заходів), build_financing_table/
    load_financing_data (фінансування) і load_strat_matrix (ієрархія).
    Дизайн відтворює аркуш «Інфограф_СЦ» еталонної моделі МіО.
    """
    st.markdown(_INFOGR_CSS, unsafe_allow_html=True)

    with st.expander("🧮 Формули цього режиму"):
        st.markdown(
            '<div class="formula-box"><div class="fb-title">Інфограф СЦ — 0 нових формул</div>'
            '<div class="fb-note">Цей режим нічого не рахує заново — це виключно '
            'візуальне зведення вже готових чисел: середній «Інтеграл» по цілях '
            '(режим «Інт_Оцінка»), стан виконання заходів (режим «РВ (Заходи)») '
            'і сума фактичного/планового бюджету (режим «МіО Фінансування»). '
            'До запланованих у році належать заходи, планові строки яких перетинаються з цим роком.</div></div>',
            unsafe_allow_html=True,
        )

    year_options = list(PLAN_YEARS)
    default_year = years[0] if years else year_options[0]
    sel_idx = year_options.index(default_year) if default_year in year_options else 0

    goals = strat_df[strat_df["object_type"] == "goal"].copy()
    tasks = strat_df[strat_df["object_type"] == "task"].copy()
    measures_all = strat_df[strat_df["object_type"] == "measure"].copy()
    goals["__code"] = goals["code"].map(raw_value)
    tasks["__code"] = tasks["code"].map(raw_value)
    measures_all["__code"] = measures_all["code"].map(raw_value)
    goal_codes_sorted = sorted(goals["__code"].unique(), key=code_sort_key)
    goal_name_by_code = {raw_value(r["code"]): raw_value(r["name"]) for _, r in goals.iterrows()}
    goal_icons = ["🏭", "⚙️", "🛡️", "💡", "👥", "📈", "🌐", "🇪🇺"]

    n_goals = len(goal_codes_sorted)
    n_tasks = tasks["__code"].nunique()

    # ── Шапка (як на еталонному аркуші «Інфограф_СЦ») ──
    st.markdown(
        '<div class="infogr-header">'
        '<div class="ih-title">СТРАТЕГІЧНИЙ ПЛАН ДІЯЛЬНОСТІ МІНІСТЕРСТВА ЕКОНОМІКИ<br>'
        'ТА ДОВКІЛЛЯ УКРАЇНИ НА 2026–2029 РОКИ</div>'
        '<div class="ih-subtitle">ІНФОГРАФІКА СТРАТЕГІЧНИХ ЦІЛЕЙ</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    def _bar_width(value, vmax):
        if vmax <= 0:
            return 25
        return int(25 + 67 * (math.sqrt(value) / math.sqrt(vmax)))

    head_l, head_r = st.columns([6, 1])
    with head_r:
        sel_year = st.selectbox("Рік", year_options, index=sel_idx, key="infogr_sc_year",
                                 label_visibility="collapsed")

    # ── Заходи, «активні» в обраному році — мають ціль/орієнтир (target_{рік})
    # на цей рік. Заходи, що стартують пізніше або вже завершили дію раніше,
    # не входять до підрахунку «Заходів» саме цього року.
    active_mask = measures_all.apply(lambda measure: measure_planned_in_year(measure, sel_year), axis=1)
    measures = measures_all[active_mask].copy()
    n_measures = measures["__code"].nunique()
    kpkvk_clean = measures["kpkvk"].map(raw_value)
    n_budget_progs = kpkvk_clean.str.findall(r"\b\d{7}\b").explode().nunique()

    vmax = max(n_goals, n_tasks, n_measures, 1)

    active_codes = set(measures["__code"])
    fin_index = load_financing_data()
    fin_df = build_financing_table(strat_df, monitoring_df, fin_index, sel_year)
    if not fin_df.empty:
        fin_df = fin_df[fin_df["Захід"].map(raw_value).isin(active_codes)]
    total_plan_bln, _, fin_pct = summarize_financing(fin_df)
    budget_label = f"{total_plan_bln * 1000:,.0f} млн грн" if total_plan_bln is not None else "—"

    with head_l:
        st.markdown(
            '<div class="infogr-planned-wrap">'
            '<div class="ip-icon">📋</div>'
            '<div class="infogr-planned-label">ЗАПЛАНОВАНО:</div>'
            '<div class="ip-bars">'
            f'<div class="ip-row"><span class="ip-label">ЦІЛЕЙ</span>'
            f'<div class="ip-bar" style="width:{_bar_width(n_goals, vmax)}%;background:#BFD3F2;">{n_goals}</div></div>'
            f'<div class="ip-row"><span class="ip-label">ЗАВДАННЯ</span>'
            f'<div class="ip-bar" style="width:{_bar_width(n_tasks, vmax)}%;background:#4D8DFF;">{n_tasks}</div></div>'
            f'<div class="ip-row"><span class="ip-label">ЗАХОДІВ</span>'
            f'<div class="ip-bar" style="width:{_bar_width(n_measures, vmax)}%;background:#032A63;">{n_measures}</div></div>'
            '</div>'
            '<div class="infogr-stat"><div class="is-icon">🗄️</div>'
            f'<div class="is-val">{n_budget_progs}</div><div class="is-lbl">БЮДЖЕТНИХ<br>ПРОГРАМ</div></div>'
            '<div class="infogr-stat"><div class="is-icon">💰</div>'
            f'<div class="is-val">{budget_label}</div><div class="is-lbl">БЮДЖЕТНІ<br>КОШТИ</div></div>'
            '</div>'.replace(",", " "),
            unsafe_allow_html=True,
        )

    rv_df = build_rv_measures_table(strat_df, monitoring_df, sel_year)
    done_by_goal = {}
    if not rv_df.empty:
        rv_df = rv_df[rv_df["Захід"].map(raw_value).isin(active_codes)].copy()
        rv_df["__goal_code"] = rv_df["Захід"].map(
            lambda c: next((g for g in goal_codes_sorted if raw_value(c).startswith(g)), "")
        )
        for gcode, grp in rv_df.groupby("__goal_code"):
            done_by_goal[gcode] = int((grp["Кінцевий результат"] == "Виконано").sum())

    def _is_finite_num(v):
        return isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v))

    _, goals_int_df = build_integral_table(strat_df, monitoring_df)
    int_col = f"Інтеграл {sel_year}"
    int_by_goal = {}
    if not goals_int_df.empty and int_col in goals_int_df.columns:
        for _, r in goals_int_df.iterrows():
            int_by_goal[raw_value(r["Код"])] = r[int_col]

    finite_vals = [v for v in int_by_goal.values() if _is_finite_num(v)]
    avg_progress = (sum(finite_vals) / len(finite_vals)) if finite_vals else None
    fin_pct = min(100.0, fin_pct) if fin_pct is not None else None

    # ── Два донати: загальний прогрес і фінансування ──
    st.markdown("<div style='height:14px;'></div>", unsafe_allow_html=True)
    col1, col2 = st.columns(2, gap="large")

    def _render_donut(container, title, pct, color):
        with container:
            st.markdown(f'<div class="infogr-donut-title">{title}</div>', unsafe_allow_html=True)
            cA, cB = st.columns([4, 1])
            with cA:
                if pct is None:
                    st.caption("Немає оцінки")
                    return
                donut_df = pd.DataFrame({
                    "Статус": ["Виконано", "Залишок"],
                    "Значення": [pct, max(0.0, 100.0 - pct)],
                })
                fig = px.pie(
                    donut_df, names="Статус", values="Значення", color="Статус",
                    color_discrete_map={"Виконано": color, "Залишок": "#DCE4F0"},
                    hole=0.68,
                )
                fig.update_traces(textinfo="none", sort=False)
                fig.add_annotation(text=f"{pct:.2f}%", showarrow=False,
                                    font=dict(size=22, color="#132238", family="Inter"))
                fig.update_layout(height=230, margin=dict(l=6, r=6, t=6, b=6),
                                   paper_bgcolor="white", showlegend=False)
                st.plotly_chart(fig, use_container_width=True)
            with cB:
                st.markdown(
                    '<div class="infogr-target-mark">🎯<br>100%</div>',
                    unsafe_allow_html=True,
                )

    _render_donut(col1, "ЗАГАЛЬНИЙ ПРОГРЕС<br>ВИКОНАННЯ СТРАТПЛАНУ", avg_progress, "#032A63")
    _render_donut(col2, "ФІНАНСУВАННЯ ЗАХОДІВ<br>ВИКОНАННЯ ПЛАНУ", fin_pct, "#118847")

    # ── Радар: інтегральна оцінка за два суміжні роки ──
    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
    prev_year = sel_year - 1 if (sel_year - 1) in year_options else None
    radar_years = [y for y in [prev_year, sel_year] if y is not None]
    years_label = f"{radar_years[0]}-{radar_years[-1]}" if len(radar_years) > 1 else str(sel_year)
    st.markdown(
        f'<div class="infogr-radar-title">ІНТЕГРАЛЬНА ОЦІНКА '
        f'<span class="infogr-radar-sub">за {years_label} роки</span></div>',
        unsafe_allow_html=True,
    )

    rcol1, rcol2 = st.columns([1.3, 1], gap="large")
    cats = [f"СЦ{i+1}" for i in range(len(goal_codes_sorted))]
    radar_colors = {radar_years[0]: "#BFD3F2"} if len(radar_years) > 1 else {}
    radar_colors[sel_year] = "#032A63"

    int_by_goal_year = {}
    for y in radar_years:
        if y == sel_year:
            int_by_goal_year[y] = int_by_goal
        else:
            _, gdf_y = build_integral_table(strat_df, monitoring_df)
            col_y = f"Інтеграл {y}"
            d = {}
            if not gdf_y.empty and col_y in gdf_y.columns:
                for _, r in gdf_y.iterrows():
                    d[raw_value(r["Код"])] = r[col_y]
            int_by_goal_year[y] = d

    with rcol1:
        if cats:
            fig = go.Figure()
            for y in radar_years:
                vals = [numeric_percent(int_by_goal_year[y].get(g)) for g in goal_codes_sorted]
                cats_closed = cats + [cats[0]]
                vals_closed = vals + [vals[0]]
                fig.add_trace(go.Scatterpolar(
                    r=vals_closed, theta=cats_closed, fill="toself",
                    fillcolor=f"rgba(28,63,99,{0.10 if y == sel_year else 0.06})",
                    line=dict(color=radar_colors[y], width=2), name=str(y),
                ))
            fig.update_layout(
                polar=dict(radialaxis=dict(visible=True, range=[0, 100], tickfont=dict(size=9),
                                            ticksuffix="%"),
                           angularaxis=dict(tickfont=dict(size=10))),
                height=330, paper_bgcolor="white", margin=dict(l=20, r=20, t=10, b=10),
                legend=dict(orientation="h", font=dict(size=11), x=0.5, xanchor="center", y=1.08),
            )
            st.plotly_chart(fig, use_container_width=True)

    with rcol2:
        st.markdown(
            '<div style="font-size:11px;font-weight:800;color:#8A6400;text-align:right;'
            'margin-bottom:4px;">за звітний рік</div>',
            unsafe_allow_html=True,
        )
        for g, c in zip(goal_codes_sorted, cats):
            v = numeric_percent(int_by_goal.get(g))
            label = f"{v:.2f}%" if v is not None else "х"
            color = "#118847" if v is not None and v >= 80 else "#DC4A4A"
            st.markdown(
                '<div class="infogr-axis-row">'
                f'<span class="infogr-axis-label">{c.lower()}</span>'
                f'<span class="infogr-axis-pct" style="color:{color};">{label}</span>'
                f'<div class="infogr-axis-bar-bg"><div class="infogr-axis-bar-fill" '
                f'style="width:{min(100, v or 0):.2f}%;background:{color};"></div></div>'
                '<span class="infogr-axis-flag">🚩 100%</span>'
                '</div>',
                unsafe_allow_html=True,
            )

    # ── Таблиця стратегічних цілей ──
    st.markdown("<div style='height:16px;'></div>", unsafe_allow_html=True)
    st.markdown(f"<div style='font-weight:800;font-size:13px;color:#132238;'>{sel_year} РІК</div>",
                unsafe_allow_html=True)
    st.markdown(
        '<div class="infogr-goal-row head">'
        '<span></span><span class="igr-name">Стратегічна ціль</span>'
        '<span>Завдань</span><span>Заходів<br>всього</span>'
        '<span>з них<br>виконано</span><span>Бюджетних<br>програм</span>'
        '</div>',
        unsafe_allow_html=True,
    )
    for i, g in enumerate(goal_codes_sorted):
        n_g_tasks = tasks[tasks["__code"].str.startswith(g)]["__code"].nunique()
        n_g_measures = measures[measures["__code"].str.startswith(g)]["__code"].nunique()
        n_g_done = done_by_goal.get(g, 0)
        kpkvk_g = kpkvk_clean[measures["__code"].str.startswith(g)]
        n_g_budget = kpkvk_g.str.findall(r"\b\d{7}\b").explode().nunique()
        done_pct = (n_g_done / n_g_measures * 100.0) if n_g_measures else 0.0
        icon = goal_icons[i % len(goal_icons)]
        st.markdown(
            '<div class="infogr-goal-row">'
            f'<span class="infogr-goal-icon">{icon}</span>'
            f'<span class="infogr-goal-name">{g} {goal_name_by_code.get(g, "").upper()}</span>'
            f'<span class="infogr-goal-num">{n_g_tasks}</span>'
            f'<span class="infogr-goal-num">{n_g_measures}</span>'
            f'<span class="infogr-goal-num">{n_g_done} з {n_g_measures}'
            f'<div class="infogr-goal-meas-bar"><div class="infogr-goal-meas-fill" '
            f'style="width:{done_pct:.0f}%;"></div></div></span>'
            f'<span class="infogr-goal-num">{n_g_budget}</span>'
            '</div>',
            unsafe_allow_html=True,
        )


def render_mode_infogr_sczz(strat_df, monitoring_df, years):
    """Режим «Інфограф_СЦ.З.з» — деталізація стратегічної цілі за завданнями.

    Підв'язаний до тих самих джерел, що й «Інфограф СЦ»: build_mio_goals_tasks_table/
    build_integral_table (показники й інтеграл цілі/завдань), build_rv_measures_table
    (стан виконання заходів), load_strat_matrix (ієрархія). Дизайн відтворює аркуш
    «Інфограф_СЦ.З.з» еталонної моделі МіО — у розрізі завдань обраної стратегічної цілі.
    """
    st.markdown(_INFOGR_CSS, unsafe_allow_html=True)

    with st.expander("🧮 Формули цього режиму"):
        st.markdown(
            '<div class="formula-box"><div class="fb-title">Інфограф_СЦ.З.з — 0 нових формул</div>'
            '<div class="fb-note">Так само, як і «Інфограф СЦ» — жодних нових обчислень, '
            'лише те саме зведення (Інт_Оцінка, РВ (Заходи), МіО цілі/завдання), '
            'звужене до завдань ОДНІЄЇ обраної вами стратегічної цілі.</div></div>',
            unsafe_allow_html=True,
        )

    year_options = list(PLAN_YEARS)
    default_year = years[0] if years else year_options[0]
    sel_idx = year_options.index(default_year) if default_year in year_options else 0

    goals = strat_df[strat_df["object_type"] == "goal"].copy()
    tasks = strat_df[strat_df["object_type"] == "task"].copy()
    measures_all = strat_df[strat_df["object_type"] == "measure"].copy()
    goals["__code"] = goals["code"].map(raw_value)
    tasks["__code"] = tasks["code"].map(raw_value)
    measures_all["__code"] = measures_all["code"].map(raw_value)
    goal_codes_sorted = sorted(goals["__code"].unique(), key=code_sort_key)
    goal_name_by_code = {raw_value(r["code"]): raw_value(r["name"]) for _, r in goals.iterrows()}

    if not goal_codes_sorted:
        st.info("Немає даних стратегічних цілей.")
        return

    st.markdown(
        '<div class="infogr-header">'
        '<div class="ih-title">СТРАТЕГІЧНИЙ ПЛАН ДІЯЛЬНОСТІ МІНІСТЕРСТВА ЕКОНОМІКИ<br>'
        'ТА ДОВКІЛЛЯ УКРАЇНИ НА 2026–2029 РОКИ</div>'
        '<div class="ih-subtitle">ІНФОГРАФІКА СТРАТЕГІЧНИХ ЗАВДАНЬ</div>'
        '</div>',
        unsafe_allow_html=True,
    )

    head_l, head_m, head_r = st.columns([2.2, 4.4, 1])
    with head_l:
        gsel_idx = st.selectbox(
            "Стратегічна ціль", list(range(len(goal_codes_sorted))), index=0,
            format_func=lambda i: f"Стратегічна ціль {goal_codes_sorted[i].rstrip('.')}",
            key="infogr_sczz_goal", label_visibility="collapsed",
        )
    sel_goal = goal_codes_sorted[gsel_idx]
    with head_m:
        st.markdown(
            f'<div class="iz-goaltitle">{goal_name_by_code.get(sel_goal, "")}</div>',
            unsafe_allow_html=True,
        )
    with head_r:
        sel_year = st.selectbox("Рік", year_options, index=sel_idx, key="infogr_sczz_year",
                                 label_visibility="collapsed")

    active_mask = measures_all.apply(lambda measure: measure_planned_in_year(measure, sel_year), axis=1)
    measures_active = measures_all[active_mask].copy()
    g_measures = measures_active[measures_active["__code"].str.startswith(sel_goal)].copy()
    g_tasks = tasks[tasks["__code"].str.startswith(sel_goal)].copy()

    n_measures = g_measures["__code"].nunique()
    depts = g_measures["department"].map(raw_value)
    n_depts = depts[depts.str.strip() != ""].nunique()

    rv_df_goal = build_rv_measures_table(strat_df, monitoring_df, sel_year)
    if not rv_df_goal.empty:
        rv_df_goal = rv_df_goal[rv_df_goal["Захід"].map(raw_value).isin(set(g_measures["__code"]))]

    _, goals_int_df = build_integral_table(strat_df, monitoring_df)
    int_col = f"Інтеграл {sel_year}"
    int_val = None
    if not goals_int_df.empty and int_col in goals_int_df.columns:
        match = goals_int_df[goals_int_df["Код"].map(raw_value) == sel_goal]
        if not match.empty:
            int_val = match.iloc[0][int_col]

    int_pct = numeric_percent(int_val)

    hierarchy = build_rv_goals_table(strat_df, monitoring_df, sel_year)
    hierarchy_scores = {
        row["Код"]: numeric_percent(row["Бал · РІК"])
        for _, row in hierarchy.iterrows()
    }
    goal_score = hierarchy_scores.get(sel_goal)
    measures_score_pct = goal_score * 100 if goal_score is not None else None

    mio_table = build_mio_goals_tasks_table(strat_df, monitoring_df)
    goal_ind_rows = pd.DataFrame()
    if not mio_table.empty:
        goal_ind_rows = mio_table[(mio_table["Рівень"] == "goal")
                                   & (mio_table["Код"].map(raw_value) == sel_goal)]
    ind_scores = []
    if not goal_ind_rows.empty and f"Оцінка {sel_year}" in goal_ind_rows.columns:
        ind_scores = [v for v in goal_ind_rows[f"Оцінка {sel_year}"] if isinstance(v, (int, float))]
    indicators_score_pct = sum(ind_scores) / len(ind_scores) if ind_scores else None
    measures_label = f"{measures_score_pct:.0f}%" if measures_score_pct is not None else "х"
    indicators_label = f"{indicators_score_pct:.0f}%" if indicators_score_pct is not None else "х"

    st.markdown(
        '<div class="iz-kpi-row">'
        f'<div class="iz-kpi"><div class="kv">{n_measures}</div><div class="kl">ЗАПЛАНОВАНО<br>ЗАХОДІВ</div></div>'
        f'<div class="iz-kpi"><div class="kv">{n_depts}</div><div class="kl">ЗАЛУЧЕНО<br>СТРУКТУРНИХ ПІДРОЗДІЛІВ</div></div>'
        f'<div class="iz-kpi"><div class="kv">{measures_label}</div>'
        '<div class="kl">ЗВЕДЕНА ОЦІНКА<br>ВИКОНАННЯ ЗАХОДІВ</div></div>'
        f'<div class="iz-kpi"><div class="kv">{indicators_label}</div>'
        '<div class="kl">ЗВЕДЕНА ОЦІНКА ПРОГРЕСУ<br>ПО ІНДИКАТОРАХ ЦІЛІ</div></div>'
        '</div>',
        unsafe_allow_html=True,
    )

    gcol1, gcol2 = st.columns([2, 1])
    with gcol1:
        if not goal_ind_rows.empty:
            head = ("<tr><th class='iz-left'>Індикатор</th>"
                    f"<th>Факт {sel_year}</th><th>Оцінка прогресу, %</th><th>Ціль 2028</th></tr>")
            body = ""
            for _, r in goal_ind_rows.iterrows():
                fact_y = r.get(f"Факт {sel_year}", "")
                score_y = r.get(f"Оцінка {sel_year}", "")
                score_str = f"{score_y:.1f}" if isinstance(score_y, (int, float)) else raw_value(score_y)
                body += (f"<tr><td class='iz-left'>{raw_value(r['Індикатор'])}</td>"
                         f"<td>{raw_value(fact_y)}</td><td>{score_str}</td>"
                         f"<td>{raw_value(r['Ціль 2028'])}</td></tr>")
            st.markdown(f"<div class='mio-tablewrap'><table class='iz-ind-table'>{head}{body}</table></div>", unsafe_allow_html=True)
        else:
            st.info("Немає показників цілі.")
    with gcol2:
        if int_pct is None:
            st.caption("Інтегральна оцінка: х")
        else:
            fig = go.Figure(go.Indicator(
                mode="gauge+number",
                value=int_pct,
                number={"suffix": "%", "font": {"size": 26}},
                gauge={
                    "axis": {"range": [0, 100]},
                    "bar": {"color": "#032A63"},
                    "steps": [
                        {"range": [0, 50], "color": "#DC4A4A"},
                        {"range": [50, 90], "color": "#F4B400"},
                        {"range": [90, 100], "color": "#1E9E57"},
                    ],
                },
                title={"text": "ІНТЕГРАЛЬНА<br>ОЦІНКА", "font": {"size": 12}},
            ))
            fig.update_layout(height=190, margin=dict(l=18, r=18, t=40, b=4), paper_bgcolor="white")
            st.plotly_chart(fig, use_container_width=True)

    # ── Картки завдань ──
    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)
    task_codes_sorted = sorted(g_tasks["__code"].unique(), key=code_sort_key)
    task_name_by_code = {raw_value(r["code"]): raw_value(r["name"]) for _, r in g_tasks.iterrows()}

    cols_per_row = 2
    for start in range(0, len(task_codes_sorted), cols_per_row):
        row_codes = task_codes_sorted[start:start + cols_per_row]
        row_cols = st.columns(cols_per_row, gap="large")
        for col, tcode in zip(row_cols, row_codes):
            with col:
                t_measures = g_measures[g_measures["__code"].str.startswith(tcode)].copy()
                t_rv = rv_df_goal[rv_df_goal["Захід"].map(raw_value).isin(set(t_measures["__code"]))] \
                    if not rv_df_goal.empty else pd.DataFrame()

                score = hierarchy_scores.get(tcode)
                t_score = score * 100 if score is not None else None
                t_label = f"{t_score:.0f}%" if t_score is not None else "х"
                t_color = level_color(t_score)

                t_ind_rows = pd.DataFrame()
                if not mio_table.empty:
                    t_ind_rows = mio_table[(mio_table["Рівень"] == "task")
                                            & (mio_table["Код"].map(raw_value) == tcode)]

                ind_html = ""
                if not t_ind_rows.empty:
                    for _, r in t_ind_rows.iterrows():
                        fact_y = r.get(f"Факт {sel_year}", "")
                        score_y = r.get(f"Оцінка {sel_year}", "")
                        score_str = f"{score_y:.0f}%" if isinstance(score_y, (int, float)) else raw_value(score_y)
                        ind_html += (
                            '<div style="display:flex;justify-content:space-between;font-size:11px;'
                            'padding:4px 0;border-bottom:1px solid #F7F9FC;">'
                            f'<span style="color:#61708A;">{raw_value(r["Індикатор"])}</span>'
                            f'<span style="font-weight:800;color:#132238;white-space:nowrap;'
                            f'padding-left:10px;">{raw_value(fact_y)} · {score_str}</span></div>'
                        )

                n_t_measures = t_measures["__code"].nunique()
                st.markdown(
                    '<div class="iz-task-card">'
                    f'<div class="iz-task-title">ЗАВДАННЯ {tcode.rstrip(".")}</div>'
                    f'<div class="iz-task-name">{task_name_by_code.get(tcode, "")} '
                    f'· {n_t_measures} заходів</div>'
                    '<div class="iz-task-score-bar">'
                    f'<div class="iz-task-score-fill" style="width:{min(100, t_score or 0):.0f}%;'
                    f'background:{t_color};">{t_label}</div></div>'
                    f'{ind_html}'
                    '</div>',
                    unsafe_allow_html=True,
                )

    # ── Стан виконання заходів по завданнях ──
    st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)
    for tcode in task_codes_sorted:
        t_measures = g_measures[g_measures["__code"].str.startswith(tcode)].copy()
        n_t_measures = t_measures["__code"].nunique()
        if n_t_measures == 0:
            continue
        t_rv = rv_df_goal[rv_df_goal["Захід"].map(raw_value).isin(set(t_measures["__code"]))] \
            if not rv_df_goal.empty else pd.DataFrame()

        score = hierarchy_scores.get(tcode)
        t_score = score * 100 if score is not None else None
        t_label = f"{t_score:.0f}%" if t_score is not None else "х"

        result_counts = {ST_DONE: 0, ST_PARTIAL: 0, ST_NOTDONE: 0, ST_NOTYET: 0}
        bucket_counts = {">=90%": 0, "50-90%": 0, "<50%": 0, '"в/а"/"х"': 0}
        if not t_rv.empty:
            for _, rr in t_rv.iterrows():
                res = rr["Кінцевий результат"]
                if res in result_counts:
                    result_counts[res] += 1
                bal = rr["Бал · РІК"]
                if isinstance(bal, (int, float)):
                    pct = bal * 100.0
                    if pct >= 90:
                        bucket_counts[">=90%"] += 1
                    elif pct >= 50:
                        bucket_counts["50-90%"] += 1
                    else:
                        bucket_counts["<50%"] += 1
                else:
                    bucket_counts['"в/а"/"х"'] += 1

        st.markdown(
            f"<div style='font-weight:800;font-size:12.5px;color:#032A63;margin-top:10px;'>"
            f"СТАН ВИКОНАННЯ ЗАХОДІВ ЗАВДАННЯ {tcode.rstrip('.')}</div>",
            unsafe_allow_html=True,
        )
        scol1, scol2 = st.columns([2, 1.4])
        with scol1:
            st.markdown(
                f"<div style='font-size:12px;color:#61708A;margin-bottom:4px;'>"
                f"Заплановано: <b>{n_t_measures}</b> заходів &nbsp;·&nbsp; "
                f"Зведена оцінка виконання заходів: <b>{t_label}</b></div>",
                unsafe_allow_html=True,
            )
            chips = "".join(
                f'<span class="iz-status-chip" style="background:#F7F9FC;color:#132238;">'
                f'{label} {cnt} з {n_t_measures}</span>'
                for label, cnt in result_counts.items()
            )
            st.markdown(f"<div class='iz-status-row'>{chips}</div>", unsafe_allow_html=True)
        with scol2:
            bucket_str = " · ".join(f"{k}: {v}" for k, v in bucket_counts.items())
            st.markdown(
                f"<div style='font-size:11px;color:#61708A;'>Розподіл заходів за оцінкою "
                f"виконання:<br>{bucket_str}</div>",
                unsafe_allow_html=True,
            )


def render_mode_placeholder(mode_label):
    sheet_map = {
        MODE_RV_MEAS:  ("РВ (Заходи)", "Розрахунок виконання на рівні заходів."),
        MODE_RV_GOALS: ("РВ (СЦ, Завдання)_РОЗРАХ", "Розрахунок виконання за стратегічними цілями та завданнями."),
        MODE_MIO_GT:   ("МіО_цілі_завдан", "Моніторинг та оцінка індикаторів цілей і завдань."),
        MODE_INTEGRAL: ("Інт_Оцінка", "Інтегральна оцінка (зважена 20/30/50)."),
        MODE_INFOGR_SCZZ: ("Інфограф_СЦ.З.з",
                           "Інфографіка за стратегічними цілями, завданнями та заходами (деталізований розріз)."),
    }
    name, desc = sheet_map.get(mode_label, (mode_label, ""))
    st.markdown(f"""
    <div class="mio-placeholder">
        <div class="big">🚧</div>
        <div class="ttl">Режим «{name}» — у розробці</div>
        <div>{desc}</div>
        <div style="margin-top:10px;font-size:13px;color:#61708A;">
            Реалізуємо поетапно, за тією ж логікою формул, що й «М_заходи».
        </div>
    </div>
    """, unsafe_allow_html=True)


# ============================================================
# ЕКСПОРТ ОЦІНКИ МіО (ТЗ МіО-19: Excel + Docx + PDF, обов'язково)
# ============================================================
#
# Excel — усі проміжні розрахунки («М_заходи», «РВ (Заходи)»,
# «РВ (СЦ, Завдання)», «Інт_Оцінка») за обрані роки.
# Docx — автоматична аналітична записка суцільною прозою + зведені таблиці.
# PDF — презентація з графіками (той самий фірмовий шаблон, що й Dashboard).

def _mio_year_facts(year: int) -> dict:
    """Ключові факти одного року з «РВ (Заходи)» для записки/KPI."""
    facts = {"year": year, "total": 0, "done": 0, "partial": 0,
             "notdone": 0, "excluded": 0, "score": None}
    try:
        rv = build_rv_measures_table(strat_df, monitoring_df, year)
    except Exception:
        return facts
    if rv is None or rv.empty:
        return facts
    facts["total"] = len(rv)
    res_col = next((c for c in rv.columns if "результат" in str(c).lower()), None)
    bal_col = "Бал · РІК"
    if res_col:
        vals = rv[res_col].astype(str)
        facts["done"] = int((vals == ST_DONE).sum())
        facts["partial"] = int((vals == ST_PARTIAL).sum())
        facts["notdone"] = int((vals == ST_NOTDONE).sum())
        facts["excluded"] = int((~vals.isin([ST_DONE, ST_PARTIAL, ST_NOTDONE])).sum())
    if bal_col in rv:
        nums = pd.to_numeric(rv[bal_col], errors="coerce").dropna()
        if len(nums):
            facts["score"] = float(nums.mean()) * 100.0
    return facts


def _mio_build_note_text(facts_by_year: list[dict], data_mode: str, deputies: list[str]) -> str:
    """Аналітична записка суцільною прозою (без маркованих списків)."""
    parts = [
        "Оцінка сформована автоматично системою моніторингу стратегічного "
        f"плану за методологією моделі «Оцінка МіО». Джерело даних — {data_mode.lower()}. "
        "Ручні закриття заходів враховані як повноцінні офіційні дані."
    ]
    if deputies:
        parts.append(f"Відбір за заступниками Міністра — {', '.join(deputies)}.")
    for f in facts_by_year:
        counted = f["total"] - f["excluded"]
        sc = (f"зведена оцінка виконання заходів становить {f['score']:.1f} "
              f"відсотка" if f["score"] is not None
              else "зведена оцінка виконання наразі не розраховується через "
                   "відсутність даних")
        parts.append(
            f"За {f['year']} рік у розрахунок включено {counted} заходів "
            f"(усього у вибірці {f['total']}, з них {f['excluded']} "
            f"не мають визначеного кінцевого результату). Статус "
            f"«Виконано» мають {f['done']} заходів, «Частково виконано» — "
            f"{f['partial']}, «Не виконано» — {f['notdone']}; {sc}."
        )
    return " ".join(parts)


def _mio_export_figures(facts, _goals_df):
    """Той самий набір діаграм для Docx і PDF — щоб вони були ідентичні."""
    figures = []
    _f_years = [str(f["year"]) for f in facts]
    fig_status = go.Figure()
    for label, key, color in [
        (ST_DONE, "done", "#1E9E57"),
        (ST_PARTIAL, "partial", "#F4B400"),
        (ST_NOTDONE, "notdone", "#DC4A4A"),
        ("Без визначеного результату", "excluded", "#8A96A8"),
    ]:
        fig_status.add_trace(go.Bar(
            name=label, x=_f_years, y=[f[key] for f in facts],
            marker_color=color,
        ))
    fig_status.update_layout(
        barmode="stack", title="Розподіл заходів за станом виконання",
        paper_bgcolor="white", plot_bgcolor="white", height=420,
    )
    figures.append(("Стан виконання заходів", fig_status))
    try:
        if _goals_df is not None and not _goals_df.empty:
            fig_goals = go.Figure()
            for fact in facts:
                year = fact["year"]
                column = f"Інтеграл {year}"
                if column not in _goals_df:
                    continue
                integral = pd.to_numeric(_goals_df[column], errors="coerce")
                if integral.notna().any():
                    fig_goals.add_bar(x=_goals_df["Код"], y=integral, name=str(year))
            if fig_goals.data:
                fig_goals.update_layout(
                    title="Інтегральна оцінка за цілями",
                    paper_bgcolor="white", plot_bgcolor="white", height=420,
                )
                figures.append(("Інтегральна оцінка за цілями", fig_goals))
    except Exception as exc:
        show_warning(
            "Частину графіків експорту МіО не сформовано.",
            exc,
            "Побудова графіків експорту МіО",
        )
    return figures


def render_mio_export_block(mio_years: list[int]) -> None:
    with st.expander("📤 Експорт оцінки МіО (Excel · Docx · PDF)"):
        st.caption(
            "Excel містить усі проміжні розрахунки за аркушами моделі; "
            "Docx — автоматичну аналітичну записку та зведені таблиці; "
            "PDF — презентацію з графіками для керівництва."
        )
        if st.button("Сформувати файли експорту",
                     use_container_width=True, key="mio_export_build_v19"):
            with st.spinner("Формую файли експорту оцінки МіО..."):
                _mio_export_files = {}
                facts = [_mio_year_facts(y) for y in mio_years]
                _goals_df = pd.DataFrame()

                # ---------- Excel ----------
                try:
                    sheets = {}
                    for y in mio_years:
                        try:
                            sheets[f"М_заходи {y}"] = build_mio_measures_table(
                                strat_df, monitoring_df, y)
                        except Exception as exc:
                            show_warning(
                                f"Аркуш «М_заходи {y}» не сформовано.", exc,
                                "Формування аркуша М_заходи для експорту МіО",
                            )
                        try:
                            sheets[f"РВ Заходи {y}"] = build_rv_measures_table(
                                strat_df, monitoring_df, y)
                        except Exception as exc:
                            show_warning(
                                f"Аркуш «РВ Заходи {y}» не сформовано.", exc,
                                "Формування аркуша РВ Заходи для експорту МіО",
                            )
                        try:
                            sheets[f"РВ СЦ Завдання {y}"] = build_rv_goals_table(
                                strat_df, monitoring_df, y)
                        except Exception as exc:
                            show_warning(
                                f"Аркуш «РВ СЦ Завдання {y}» не сформовано.", exc,
                                "Формування аркуша РВ СЦ Завдання для експорту МіО",
                            )
                    try:
                        _gt_df = build_mio_goals_tasks_table(
                            strat_df, monitoring_df)
                        if _gt_df is not None and not _gt_df.empty:
                            sheets["МіО СЦ-Завдання"] = _gt_df
                    except Exception as exc:
                        show_warning(
                            "Аркуш «МіО СЦ-Завдання» не сформовано.", exc,
                            "Формування аркуша МіО СЦ-Завдання",
                        )
                    try:
                        _rows_df, _goals_df = build_integral_table(
                            strat_df, monitoring_df, years=tuple(mio_years))
                        if _rows_df is not None and not _rows_df.empty:
                            sheets["Інт_Оцінка (детально)"] = _rows_df
                        if _goals_df is not None and not _goals_df.empty:
                            sheets["Інт_Оцінка (цілі)"] = _goals_df
                    except Exception as exc:
                        show_warning(
                            "Аркуші інтегральної оцінки не сформовано.", exc,
                            "Формування інтегральної оцінки для експорту МіО",
                        )
                        _goals_df = pd.DataFrame()
                    try:
                        _fin_index = load_financing_data()
                        for y in mio_years:
                            _fin_df = build_financing_table(
                                strat_df, monitoring_df, _fin_index, y)
                            if _fin_df is not None and not _fin_df.empty:
                                sheets[f"Фінансування {y}"] = _fin_df
                    except Exception as exc:
                        show_warning(
                            "Аркуші фінансування не сформовано.", exc,
                            "Формування фінансування для експорту МіО",
                        )
                    sheets = {k: v for k, v in sheets.items()
                              if v is not None and not v.empty}
                    if sheets:
                        _mio_export_files["xlsx"] = write_styled_excel(
                            sheets, freeze_first_col=1)
                except Exception as exc:
                    show_warning("Excel-файл МіО не сформовано.", exc, "Формування Excel-експорту МіО")

                # ---------- Docx ----------
                try:
                    from docx import Document
                    from docx.shared import Pt
                    from docx.enum.text import WD_ALIGN_PARAGRAPH

                    doc = Document()
                    h = doc.add_heading(
                        "Оцінка моніторингу та оцінювання (МіО) "
                        "стратегічного плану", level=1)
                    h.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    meta = doc.add_paragraph(
                        f"Сформовано автоматично {now_kyiv().strftime('%d.%m.%Y %H:%M')} · "
                        f"Роки: {', '.join(str(y) for y in mio_years)} · "
                        f"Джерело даних: {mio_data_mode}"
                    )
                    meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    doc.add_heading("Аналітична записка", level=2)
                    p = doc.add_paragraph(_mio_build_note_text(facts, mio_data_mode, selected_deputies))
                    p.paragraph_format.first_line_indent = Pt(20)

                    # ТЗ-правка (09.07.2026, п.6): аналітична записка — З
                    # ГРАФІКАМИ. Вбудовуємо ті самі діаграми, що йдуть у PDF.
                    try:
                        from docx.shared import Inches as _Inches
                        for _dx_title, _dx_fig in _mio_export_figures(facts, _goals_df):
                            _png = fig_png_bytes(_dx_fig, scale=2,
                                                 width=1000, height=520)
                            if not _png:
                                continue
                            doc.add_heading(_dx_title, level=2)
                            doc.add_picture(io.BytesIO(_png),
                                            width=_Inches(6.4))
                    except Exception as exc:
                        show_warning(
                            "Графіки не додано до Word-файлу МіО.", exc,
                            "Додавання графіків до Word-експорту МіО",
                        )

                    for y in mio_years:
                        try:
                            rvg = build_rv_goals_table(strat_df, monitoring_df, y)
                        except Exception:
                            rvg = None
                        if rvg is None or rvg.empty:
                            continue
                        doc.add_heading(
                            f"Виконання за стратегічними цілями та "
                            f"завданнями, {y} рік", level=2)
                        cols = [str(c) for c in rvg.columns]
                        t = doc.add_table(rows=1, cols=len(cols))
                        t.style = "Light Grid Accent 1"
                        for i, cname in enumerate(cols):
                            cell = t.rows[0].cells[i]
                            cell.text = cname
                            for r in cell.paragraphs[0].runs:
                                r.bold = True
                        for _, rr in rvg.iterrows():
                            row = t.add_row().cells
                            for i, cname in enumerate(cols):
                                row[i].text = raw_value(rr.get(cname, ""))
                        for row in t.rows:
                            for cell in row.cells:
                                for par in cell.paragraphs:
                                    for r in par.runs:
                                        r.font.size = Pt(8)
                    buf = io.BytesIO()
                    doc.save(buf)
                    _mio_export_files["docx"] = buf.getvalue()
                except Exception as exc:
                    show_warning("Word-файл МіО не сформовано.", exc, "Формування Word-експорту МіО")

                # ---------- PDF ----------
                try:
                    figures = _mio_export_figures(facts, _goals_df)
                    _lead = facts[0] if facts else {"score": None}
                    _score = _lead.get("score")
                    verdict_level = ("high" if (_score or 0) >= 75 else
                                     "medium" if (_score or 0) >= 50 else "low")
                    verdict_text = (
                        f"Зведена оцінка виконання заходів за "
                        f"{_lead.get('year', '')} рік: "
                        + (f"{_score:.1f}%" if _score is not None else "н/д")
                    )
                    kpi_items = [
                        ("Заходів у розрахунку",
                         str(sum(f["total"] - f["excluded"] for f in facts))),
                        ("Виконано", str(sum(f["done"] for f in facts))),
                        ("Частково", str(sum(f["partial"] for f in facts))),
                        ("Не виконано", str(sum(f["notdone"] for f in facts))),
                    ]
                    pdf_bytes = build_legacy_presentation_pdf(
                        "Оцінка МіО стратегічного плану",
                        f"Роки: {', '.join(str(y) for y in mio_years)} · {mio_data_mode}",
                        kpi_items, verdict_text, verdict_level,
                        [_mio_build_note_text(facts, mio_data_mode, selected_deputies)],
                        figures,
                    )
                    if pdf_bytes:
                        _mio_export_files["pdf"] = pdf_bytes
                except Exception as exc:
                    show_warning("PDF-файл МіО не сформовано.", exc, "Формування PDF-експорту МіО")

                st.session_state["mio_export_files_v19"] = _mio_export_files

        _files = st.session_state.get("mio_export_files_v19") or {}
        if _files:
            _stamp = now_kyiv().strftime("%Y-%m-%d")
            dcol1, dcol2, dcol3 = st.columns(3)
            if _files.get("xlsx"):
                with dcol1:
                    st.download_button(
                        "⬇️ Excel (розрахунки)", data=_files["xlsx"],
                        file_name=f"Оцінка_МіО_{_stamp}.xlsx",
                        mime="application/vnd.openxmlformats-officedocument."
                             "spreadsheetml.sheet",
                        use_container_width=True, key="mio_dl_xlsx_v19",
                    )
            if _files.get("docx"):
                with dcol2:
                    st.download_button(
                        "⬇️ Docx (записка)", data=_files["docx"],
                        file_name=f"Оцінка_МіО_записка_{_stamp}.docx",
                        mime="application/vnd.openxmlformats-officedocument."
                             "wordprocessingml.document",
                        use_container_width=True, key="mio_dl_docx_v19",
                    )
            if _files.get("pdf"):
                with dcol3:
                    st.download_button(
                        "⬇️ PDF (презентація)", data=_files["pdf"],
                        file_name=f"Оцінка_МіО_{_stamp}.pdf",
                        mime="application/pdf",
                        use_container_width=True, key="mio_dl_pdf_v19",
                    )


# Диспетчер режимів: кожен режим сторінки відповідає аркушу
# методичної моделі Excel і рендериться тут.
if strat_df.empty:
    st.info("За обраними заступниками заходів не знайдено.")
    render_footer()
    st.stop()

if active_mode in MIO_MODES:
    if active_mode == MODE_MZAHODY:
        render_mode_mzahody(strat_df, monitoring_df, mio_years)
    elif active_mode == MODE_RV_MEAS:
        render_mode_rv_meas(strat_df, monitoring_df, mio_years)
    elif active_mode == MODE_RV_GOALS:
        render_mode_rv_goals(strat_df, monitoring_df, mio_years)
    elif active_mode == MODE_MIO_GT:
        render_mode_mio_gt(strat_df, monitoring_df, mio_years)
    elif active_mode == MODE_INTEGRAL:
        render_mode_integral(strat_df, monitoring_df, mio_years)
    elif active_mode == MODE_FINANCING:
        render_mode_financing(strat_df, monitoring_df, mio_years)
    elif active_mode == MODE_INFOGR_SC:
        render_mode_infogr_sc(strat_df, monitoring_df, mio_years)
    elif active_mode == MODE_INFOGR_SCZZ:
        render_mode_infogr_sczz(strat_df, monitoring_df, mio_years)
    else:
        render_mode_placeholder(active_mode)
    render_mio_export_block(mio_years)
    render_footer()
    st.stop()


render_footer()
