import streamlit as st
from core.dashboard_kpi_ui import render_kpi_grid, set_kpi_selection
from core.deputies import deputy_options as build_deputy_options
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from core.timeutils import now_kyiv
from core.db import get_supabase_client, fetch_all
from core.page_setup import page_setup, render_footer
from core.strategic_data import load_strat_matrix as core_load_strat_matrix
from core.config import PLAN_YEARS
from core import monitoring_data
from core import statuses as core_statuses
from core import dashboard_periods as dashboard_periods_v2
from core import dashboard_risk as dashboard_risk_v2
from core import dashboard_breakdowns as dashboard_breakdowns_v2
from core import dashboard_filters as dashboard_filters_v2
from core import dashboard_finance as dashboard_finance_v2
from core.mio_shared import build_rv_measures_table
from core.period_locks import exclude_locked_periods
from core.dashboard_goal_view import render_goal_comparison
from core.indicator_direction import (
    indicator_binary_figure, indicator_binary_scale, indicator_binary_targets,
    indicator_direction_figure, indicator_direction_targets,
)
from core import dashboard_sources as dashboard_sources_v3
from core import dashboard_portfolio as dashboard_portfolio_v1
from core.dashboard_portfolio_ui import render_portfolio_overview
from core import dashboard_matrices as dashboard_matrices_v1
from core.periods import parse_period as core_parse_period
from core.periods import period_number as core_period_number
from core.periods import quarter_to_number_strict as core_quarter_to_number_strict
from core.periods import quarter_to_roman as core_quarter_to_roman
from core import operational
from core.closeouts import append_confirmed_closeout_facts
from core.exports import build_presentation_pdf
from core.presentation import build_presentation_html, build_presentation_payload, presentation_slides_by_key
from core.errors import log_cosmetic_error, show_incident
from core.access import (
    filter_actions_for_user,
    filter_requests_for_user,
    is_scope_lockable_user,
    is_scope_override_active,
    get_user_ssp_index,
    is_guest_user,
    is_admin_user,
    is_super_admin_user,
)
from core.ui import render_readonly_table, render_scope_toggle
from core.stage4 import render_measure_rows_with_card_links
from core.filters import get_source_options
from config.npa_documents import CANONICAL_NPA_DOCUMENTS, normalize_for_match
from html import escape
import re

current_user = page_setup("Дашборди (тест)", page_name="Дашборди (тест)")
supabase = get_supabase_client()

# ============================================================
# STYLE
# ============================================================

st.markdown("""
<style>
header[data-testid="stHeader"] {
    background: transparent !important;
}
@import url('https://fonts.googleapis.com/css2?family=e-Ukraine:wght@300;400;500;700&display=swap');

/* ── Base ── */
html, body, [class*="css"] {
    font-family: 'Helvetica Neue', 'Arial', sans-serif;
}

.stApp {
    background: #F7F9FC;
}

/* Subtle geometric background pattern */
.main .block-container {
    max-width: min(1500px, 98vw);
    padding: clamp(0.5rem, 2vw, 1.5rem) clamp(0.5rem, 2vw, 2rem);
    position: relative;
    z-index: 1;
}

/* ── UA accent stripe ── */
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
    padding: clamp(16px, 2.5vw, 28px) clamp(16px, 2.5vw, 32px);
    margin-bottom: 20px;
    box-shadow: 0 4px 20px rgba(0,91,187,0.08), 0 1px 4px rgba(0,0,0,0.04);
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: 16px;
}

.header-main {
    flex: 1 1 100%;
    width: 100%;
    min-width: 200px;
}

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
    line-height: 1.6;
    max-width: none;
    width: 100%;
}

.header-pills {
    flex: 0 1 auto;
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: flex-start;
    padding-top: 4px;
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
    font-size: clamp(15px, 1.4vw, 19px);
    font-weight: 800;
    color: #032A63;
    margin: 0 0 4px 0;
}

.section-subtitle {
    font-size: clamp(11px, 0.95vw, 13px);
    color: #61708A;
    margin: 0 0 14px 0;
}

/* ── Dashboard filter form ── */
/* Поля, підписи та кнопки використовують єдиний системний шаблон
   з assets/app.css. Тут залишається лише компактне оформлення
   expander додаткових параметрів, ідентичне сторінці «Головна». */
.st-key-dashboard_additional_parameters div[data-testid="stExpander"] {
    border: 1px solid #DCE4F0 !important;
    border-radius: 10px !important;
    margin: 8px 0 14px 0 !important;
    background: #FFFFFF !important;
    overflow: hidden;
}

.st-key-dashboard_additional_parameters div[data-testid="stExpander"] > details > summary {
    background: #F7F9FC !important;
    color: #132238 !important;
    border-radius: 9px !important;
    padding: 9px 12px !important;
    min-height: 38px !important;
    font-weight: 700 !important;
    box-shadow: none !important;
}

.st-key-dashboard_additional_parameters div[data-testid="stExpander"] > details > summary:hover {
    background: #EEF3F9 !important;
}

.st-key-dashboard_additional_parameters div[data-testid="stExpander"] > details > summary p {
    color: #132238 !important;
    font-size: 14px !important;
    font-weight: 700 !important;
}

.st-key-dashboard_additional_parameters div[data-testid="stExpander"] > details > summary svg {
    color: #61708A !important;
    fill: #61708A !important;
}

.dashboard-filter-subtitle {
    margin-top: 0 !important;
}

/* ── Compact section summaries ── */
.section-summary {
    background: #F8FAFD;
    border: 1px solid #DCE4F0;
    border-left: 4px solid #BFD3F2;
    border-radius: 10px;
    padding: 12px 16px;
    margin: 8px 0 18px 0;
    min-height: 84px;
    box-shadow: 0 1px 5px rgba(15, 35, 65, 0.035);
}

.section-summary-risk-high { border-left-color: #DC4A4A; }
.section-summary-risk-medium { border-left-color: #F4B400; }
.section-summary-risk-low { border-left-color: #118847; }
.section-summary-neutral { border-left-color: #4D8DFF; }

.section-summary-head {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 6px;
}

.section-summary-title {
    font-size: clamp(13px, 1.1vw, 15px);
    font-weight: 900;
    color: #032A63;
    line-height: 1.25;
}

.section-summary-badge {
    background: #FFFFFF;
    border: 1px solid #DCE4F0;
    border-radius: 999px;
    padding: 3px 9px;
    font-size: clamp(10px, 0.85vw, 12px);
    font-weight: 800;
    color: #44546A;
    white-space: nowrap;
}

.section-summary-text {
    font-size: clamp(11px, 0.95vw, 13px);
    color: #61708A;
    line-height: 1.5;
}

.section-summary-metrics {
    display: flex;
    flex-wrap: wrap;
    gap: 7px;
    margin-top: 8px;
}

.section-summary-chip {
    background: #FFFFFF;
    border: 1px solid #DCE4F0;
    border-radius: 999px;
    padding: 3px 9px;
    font-size: clamp(10px, 0.85vw, 12px);
    font-weight: 700;
    color: #44546A;
    white-space: nowrap;
}

/* ── KPI status grid ── */
.kpi-grid {
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: clamp(8px, 1.2vw, 14px);
    margin: 6px 0 4px 0;
}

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

.kpi-blue  { background: #E3EDFF; border-color: #BFD3F2; }
.kpi-blue .kpi-value { color: #4D8DFF; }
.kpi-green { background: #E4F5EC; border-color: #1E9E57; }
.kpi-red   { background: #FBE5E5; border-color: #DC4A4A; }
.kpi-red .kpi-value { color: #FF7A45; }
.kpi-yellow{ background: #FDF3D8; border-color: #F4B400; }
.kpi-yellow .kpi-value { color: #FF7A45; }
.kpi-gray  { background: #F7F9FC; border-color: #DCE4F0; }
.kpi-gray .kpi-value { color: #8A96A8; }
.kpi-card { display:block; text-decoration:none !important; cursor:pointer; color:inherit !important; }
.kpi-card:hover { transform:translateY(-2px); box-shadow:0 8px 18px rgba(15,23,42,.10); }
.kpi-card.kpi-active { outline:3px solid rgba(37,99,235,.22); border-color:#4D8DFF; }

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

.insight-item.warn { border-left-color: #FF7A45; background: #FDF3D8; }
.insight-item.danger { border-left-color: #DC4A4A; background: #FBE5E5; }
.insight-item.info { border-left-color: #00A8A8; background: #EAF1FF; }

/* ── Linear indicator rows ── */
.indicator-row {
    margin-bottom: 10px;
}

.indicator-label {
    display: flex;
    justify-content: space-between;
    font-size: clamp(11px, 0.95vw, 13px);
    font-weight: 600;
    color: #61708A;
    margin-bottom: 4px;
}

.indicator-bar-bg {
    background: #DCE4F0;
    border-radius: 99px;
    height: 8px;
    overflow: hidden;
}

.indicator-bar-fill {
    height: 100%;
    border-radius: 99px;
    transition: width 0.4s ease;
}

/* ── Chart container ── */
.chart-wrap {
    background: #ffffff;
    border: 1px solid #EAF1FF;
    border-radius: 10px;
    padding: clamp(10px, 1.5vw, 16px);
    margin-bottom: 10px;
}

.chart-title {
    font-size: clamp(12px, 1.1vw, 15px);
    font-weight: 800;
    color: #032A63;
    margin-bottom: 6px;
}

/* ── Rank table row colors; cell behavior comes only from assets/app.css ── */
.dashboard-rank-green td {
    background: #E4F5EC !important;
    color: #0C713A !important;
    font-weight: 800;
}

.dashboard-rank-yellow td {
    background: #FDF3D8 !important;
    color: #7A5A00 !important;
}

.dashboard-rank-red td {
    background: #FBE5E5 !important;
    color: #B42318 !important;
}

/* ── Methodology ── */
.methodology-box {
    background: #F7F9FC;
    border: 1px solid #DCE4F0;
    border-radius: 10px;
    padding: 16px 20px;
    font-size: clamp(11px, 0.95vw, 13px);
    color: #61708A;
    line-height: 1.7;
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

/* ── Separator ── */
.vis-separator {
    border: none;
    border-top: 1px solid #DCE4F0;
    margin: 22px 0;
}

/* ══════════════════════════════════════════════
   PRESENTATION MODE — PowerPoint-like design
   ══════════════════════════════════════════════ */

.pres-overlay {
    position: fixed;
    inset: 0;
    background: #032A63;
    z-index: 9999;
    overflow-y: auto;
    font-family: 'Helvetica Neue', 'Arial', sans-serif;
    padding: 0;
}

/* Navigation bar */
.pres-nav {
    position: sticky;
    top: 0;
    z-index: 10001;
    background: rgba(10,15,30,0.95);
    backdrop-filter: blur(12px);
    border-bottom: 1px solid rgba(255,255,255,0.08);
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 10px 32px;
}

.pres-nav-title {
    color: rgba(255,255,255,0.5);
    font-size: 12px;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    font-weight: 600;
}

.pres-nav-dots {
    display: flex;
    gap: 8px;
    align-items: center;
}

.pres-dot {
    width: 8px; height: 8px;
    border-radius: 50%;
    background: rgba(255,255,255,0.2);
    cursor: pointer;
    transition: all 0.2s;
}

.pres-dot.active {
    background: #FFD500;
    width: 24px;
    border-radius: 4px;
}

.pres-ua-bar {
    height: 3px;
    background: linear-gradient(90deg, #005BBB 50%, #FFD500 50%);
    width: 100%;
}

/* Individual slide */
.pres-slide {
    min-height: 100vh;
    display: flex;
    flex-direction: column;
    justify-content: center;
    padding: 48px 64px;
    position: relative;
    border-bottom: 1px solid rgba(255,255,255,0.04);
}

.pres-slide:last-child { border-bottom: none; }

/* Slide number */
.pres-slide-num {
    position: absolute;
    top: 24px; right: 40px;
    font-size: 11px;
    color: rgba(255,255,255,0.2);
    letter-spacing: 0.1em;
    font-weight: 600;
}

/* Slide 1 — Title slide */
.pres-slide-title {
    background: #032A63;
}

.pres-title-eyebrow {
    font-size: 11px;
    letter-spacing: 0.2em;
    text-transform: uppercase;
    color: #FFD500;
    font-weight: 700;
    margin-bottom: 20px;
}

.pres-title-h1 {
    font-size: clamp(32px, 4vw, 56px);
    font-weight: 900;
    color: #ffffff;
    line-height: 1.1;
    margin-bottom: 16px;
    max-width: 800px;
}

.pres-title-sub {
    font-size: clamp(14px, 1.4vw, 18px);
    color: rgba(255,255,255,0.5);
    max-width: 600px;
    line-height: 1.6;
    margin-bottom: 40px;
}

.pres-filter-pills {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    margin-top: 8px;
}

.pres-filter-pill {
    background: rgba(255,255,255,0.06);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 20px;
    padding: 6px 16px;
    font-size: 12px;
    color: rgba(255,255,255,0.7);
    font-weight: 600;
}

/* Slide 2 — Conclusion / Status */
.pres-slide-conclusion {
    background: #032A63;
}

.pres-slide-conclusion.ok {
    background: #032A63;
}

.pres-slide-conclusion.medium {
    background: #032A63;
}

.pres-section-label {
    font-size: 11px;
    letter-spacing: 0.18em;
    text-transform: uppercase;
    color: rgba(255,255,255,0.35);
    font-weight: 700;
    margin-bottom: 24px;
}

.pres-verdict-badge {
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 10px 24px;
    border-radius: 10px;
    font-size: clamp(18px, 2vw, 26px);
    font-weight: 900;
    margin-bottom: 20px;
}

.pres-verdict-badge.high { background: rgba(220,38,38,0.2); border: 1.5px solid #DC4A4A; color: #DC4A4A; }
.pres-verdict-badge.medium { background: rgba(217,119,6,0.2); border: 1.5px solid #FF7A45; color: #F4B400; }
.pres-verdict-badge.low { background: rgba(22,163,74,0.2); border: 1.5px solid #118847; color: #1E9E57; }

.pres-verdict-text {
    font-size: clamp(13px, 1.2vw, 16px);
    color: rgba(255,255,255,0.55);
    max-width: 680px;
    line-height: 1.7;
    margin-bottom: 40px;
}

/* Slide 3 — KPI Metrics */
.pres-slide-kpis {
    background: #032A63;
}

.pres-kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 20px;
    margin-top: 32px;
}

.pres-kpi-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px;
    padding: 28px 24px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    position: relative;
    overflow: hidden;
}

.pres-kpi-card::before {
    content: "";
    position: absolute;
    top: 0; left: 0; right: 0;
    height: 3px;
    border-radius: 14px 14px 0 0;
}

.pres-kpi-card.blue::before { background: #4D8DFF; }
.pres-kpi-card.green::before { background: #00A8A8; }
.pres-kpi-card.red::before { background: #FF7A45; }
.pres-kpi-card.yellow::before { background: #F4B400; }
.pres-kpi-card.gray::before { background: #8A96A8; }

.pres-kpi-label {
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: rgba(255,255,255,0.4);
}

.pres-kpi-value {
    font-size: clamp(36px, 4vw, 56px);
    font-weight: 900;
    color: #ffffff;
    line-height: 1;
}

.pres-kpi-sub {
    font-size: 13px;
    color: rgba(255,255,255,0.35);
    font-weight: 600;
}

/* Slide 4 — Goals */
.pres-slide-goals {
    background: #032A63;
}

.pres-goal-bar-wrap {
    margin-top: 28px;
    display: flex;
    flex-direction: column;
    gap: 14px;
}

.pres-goal-row {
    display: flex;
    align-items: center;
    gap: 16px;
}

.pres-goal-code {
    font-size: 11px;
    font-weight: 800;
    color: rgba(255,255,255,0.4);
    min-width: 36px;
    text-align: right;
}

.pres-goal-name {
    font-size: 13px;
    color: rgba(255,255,255,0.7);
    flex: 1;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    max-width: 320px;
}

.pres-goal-bar-bg {
    flex: 2;
    background: rgba(255,255,255,0.06);
    border-radius: 99px;
    height: 10px;
    overflow: hidden;
}

.pres-goal-bar-fill {
    height: 100%;
    border-radius: 99px;
}

.pres-goal-pct {
    font-size: 13px;
    font-weight: 800;
    color: #ffffff;
    min-width: 44px;
    text-align: right;
}

/* Slide 5 — Risk */
.pres-slide-risks {
    background: #032A63;
}

.pres-risk-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 20px;
    margin-top: 32px;
}

.pres-risk-card {
    border-radius: 14px;
    padding: 28px 24px;
    display: flex;
    flex-direction: column;
    gap: 8px;
}

.pres-risk-card.high { background: rgba(220,38,38,0.12); border: 1.5px solid rgba(220,38,38,0.3); }
.pres-risk-card.medium { background: rgba(217,119,6,0.1); border: 1.5px solid rgba(217,119,6,0.25); }
.pres-risk-card.low { background: rgba(22,163,74,0.1); border: 1.5px solid rgba(22,163,74,0.25); }

.pres-risk-label { font-size: 11px; font-weight: 700; letter-spacing: 0.1em; text-transform: uppercase; }
.pres-risk-card.high .pres-risk-label { color: #DC4A4A; }
.pres-risk-card.medium .pres-risk-label { color: #F4B400; }
.pres-risk-card.low .pres-risk-label { color: #1E9E57; }

.pres-risk-val {
    font-size: clamp(40px, 5vw, 64px);
    font-weight: 900;
    line-height: 1;
}
.pres-risk-card.high .pres-risk-val { color: #DC4A4A; }
.pres-risk-card.medium .pres-risk-val { color: #F4B400; }
.pres-risk-card.low .pres-risk-val { color: #1E9E57; }

.pres-risk-sub { font-size: 13px; color: rgba(255,255,255,0.4); font-weight: 600; }

/* Slide heading */
.pres-slide-h2 {
    font-size: clamp(24px, 2.8vw, 38px);
    font-weight: 900;
    color: #ffffff;
    margin-bottom: 4px;
    line-height: 1.15;
}

.pres-slide-hsub {
    font-size: clamp(12px, 1.1vw, 15px);
    color: rgba(255,255,255,0.4);
    margin-bottom: 0;
}

/* Progress bar for metrics slide */
.pres-metric-rows {
    margin-top: 32px;
    display: flex;
    flex-direction: column;
    gap: 20px;
}

.pres-metric-row {
    display: flex;
    align-items: center;
    gap: 20px;
}

.pres-metric-label {
    font-size: 13px;
    font-weight: 700;
    color: rgba(255,255,255,0.55);
    min-width: 220px;
}

.pres-metric-bar-bg {
    flex: 1;
    background: rgba(255,255,255,0.06);
    border-radius: 99px;
    height: 12px;
    overflow: hidden;
}

.pres-metric-bar-fill {
    height: 100%;
    border-radius: 99px;
}

.pres-metric-val {
    font-size: 16px;
    font-weight: 900;
    color: #ffffff;
    min-width: 56px;
    text-align: right;
}

/* Exit button (handled by Streamlit toggle) */
.pres-exit-hint {
    position: fixed;
    bottom: 24px;
    right: 32px;
    z-index: 10002;
    background: rgba(255,255,255,0.07);
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 11px;
    color: rgba(255,255,255,0.35);
    letter-spacing: 0.08em;
    pointer-events: none;
}



/* ── Responsive: narrow screens ── */
@media (max-width: 900px) {
    .header-card { flex-direction: column; }
    .header-pills { flex-direction: row; }
    .kpi-grid { grid-template-columns: repeat(3, 1fr); }
}

@media (max-width: 600px) {
    .kpi-grid { grid-template-columns: repeat(2, 1fr); }
}
</style>
""", unsafe_allow_html=True)


# ============================================================
# DATA LOAD
# ============================================================

@st.cache_data
def load_strat_matrix():
    """Джерело даних — core.strategic_data (правка К1);
    тут лишається тільки нормалізація фінансових колонок Dashboard."""
    result = core_load_strat_matrix().copy()

    # ── Нормалізація фінансових колонок ──────────────────────────────────────
    _empty_str = ["nan", "none", "х", "x", "", "н.д.", "-", "—"]

    def _clean_kpkvk(val):
        s = str(val).strip()
        return "" if s.lower() in _empty_str else s

    def _clean_other_source(val):
        s = str(val).strip()
        if s.lower() in _empty_str:
            return ""
        return s.rstrip()

    result["budget_kpkvk"] = result["budget_kpkvk"].apply(_clean_kpkvk)
    result["other_source"] = result["other_source"].apply(_clean_other_source)
    for year in PLAN_YEARS:
        budget = f"budget_{year}"
        other = f"other_{year}"
        result[budget] = result[budget].map(dashboard_finance_v2.matrix_plan_amount)
        result[other] = result[other].map(_clean_other_source)

    result["has_state_budget"] = result["budget_kpkvk"].astype(bool)
    result["has_other_financing"] = result["other_source"].astype(bool)

    def _financing_type(row):
        types = []
        if row["has_state_budget"]:
            types.append("Державний бюджет")
        src = str(row["other_source"]).lower()
        if row["has_other_financing"]:
            if any(kw in src for kw in ["мтд", "мбрр", "партнер", "eu ", "єс ", "iprsa"]):
                types.append("МТД / кошти партнерів")
            elif any(kw in src for kw in ["фонд", "страхування", "небюджет"]):
                types.append("Небюджетні / інші")
            else:
                types.append("МТД / кошти партнерів")
        if not types:
            types.append("Без фінансування")
        return types

    result["financing_types"] = result.apply(_financing_type, axis=1)

    return result


def load_requests():
    """Єдине читання всіх моніторингових подань для Dashboard.

    Заходи та індикатори розділяються вже після застосування однакової
    dashboard-scope логіки. Це важливо для графіків індикаторів: їхні фактичні
    подання не повинні зникати ще на етапі завантаження.
    """
    return monitoring_data.load_monitoring_requests()


# ============================================================
# HELPERS
# ============================================================

def clean(value):
    if value is None or pd.isna(value) or str(value) == "None":
        return ""
    return str(value).strip()






def parse_period(value):
    """Єдиний строгий розбір періоду через core.periods."""
    return core_parse_period(value)


def quarter_to_number(q):
    """Business parser: invalid quarters must not silently become Q1."""
    return core_quarter_to_number_strict(q)


def quarter_to_roman(q):
    """Display normalisation; business calculations use strict quarter_to_number."""
    return core_quarter_to_roman(q)


def get_goal_code(code):
    parts = str(code).split(".")
    return parts[0] + "." if parts else ""


def get_task_code(code):
    parts = str(code).split(".")
    if len(parts) >= 2:
        return f"{parts[0]}.{parts[1]}."
    return ""


def code_sort_key(code):
    parts = re.findall(r"\d+", str(code))
    return tuple(int(p) for p in parts) if parts else (9999,)


def strip_code_from_name(code, name):
    code = clean(code)
    name = clean(name)
    if code and name.startswith(code):
        return name[len(code):].lstrip(" .—-–|:")
    return name


def unique_clean_values(series):
    if series is None:
        return []
    values = []
    for item in series.dropna().astype(str).tolist():
        item = item.strip()
        if item and item.lower() not in ["nan", "none", "н.д.", "нд", "-", "—"]:
            values.append(item)
    return sorted(set(values))


def get_all_department_values(row):
    """Dashboard organizational ownership includes all main executors."""
    return [f"ССП {index}" for index in dashboard_filters_v2.main_ssp_indices(row)]


def split_department_indices(value):
    return re.findall(r"\d+", clean(value))


def ssp_sort_value(value):
    """Сортування ССП за першим числовим індексом у назві/позначенні."""
    match = re.search(r"\d+", clean(value))
    return int(match.group()) if match else 9999






def get_deputy_minister_by_main_ssp(value):
    """Compatibility wrapper over the shared main-SSP deputy resolver."""
    return dashboard_filters_v2.main_ssp_deputy({"department": value})


def add_deputy_by_ssp_column(df):
    """Attach canonical main SSP and its Deputy Minister for UI options."""
    data = df.copy()
    if data.empty:
        data["main_ssp"] = ""
        data["deputy_minister_by_ssp"] = ""
        return data
    data["main_ssp"] = data.apply(dashboard_filters_v2.main_ssp_key, axis=1)
    data["deputy_minister_by_ssp"] = data.apply(dashboard_filters_v2.main_ssp_deputy, axis=1)
    return data














RISKY_LEVELS = tuple(dashboard_risk_v2.RISKY_LEVELS)






def gauge_chart(value, title):
    number = 0.0 if value is None or pd.isna(value) else float(value)
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=number,
        number={"suffix": "%", "font": {"size": 28, "color": "#032A63"}},
        title={"text": title, "font": {"size": 14, "color": "#61708A"}},
        gauge={
            "axis": {"range": [0, 100], "tickcolor": "#8A96A8", "tickfont": {"size": 11}},
            "bar": {"color": "#005BBB", "thickness": 0.3},
            "bgcolor": "#EEF3F9", "borderwidth": 0,
        },
    ))
    fig.update_layout(height=260, margin=dict(l=20, r=20, t=50, b=10),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    return fig


def pct_value(count, total):
    if total == 0:
        return "0.0%"
    return f"{round(count / total * 100, 2)}%"


def render_insight(text, kind="default"):
    css_class = "insight-item"
    if kind == "warn":
        css_class += " warn"
    elif kind == "danger":
        css_class += " danger"
    elif kind == "info":
        css_class += " info"
    st.markdown(f'<div class="{css_class}">{text}</div>', unsafe_allow_html=True)






# ============================================================
# CORE DATA FUNCTIONS
# ============================================================










def is_failed_for_weight(row):
    risk_attention = clean(row.get("risk_level")) in dashboard_risk_v2.RISKY_LEVELS
    missing = bool(row.get("missing_required_submission", False))
    final_missing = bool(row.get("final_missing_result", False))
    conflict = bool(row.get("data_quality_conflict", False))
    final_failure = clean(row.get("forecast_kind")) == "final" and not bool(row.get("result_achieved", False))
    return bool(risk_attention or missing or final_missing or conflict or final_failure)

def weighted_failure_group(active, group_cols):
    if active.empty:
        return pd.DataFrame()
    data = active.copy()
    data = data[data["included_in_assessment"] == True].copy()
    if data.empty:
        return pd.DataFrame()
    data["failed_weight_flag"] = data.apply(is_failed_for_weight, axis=1)
    grouped = (
        data
        .groupby(group_cols, dropna=False)
        .agg(
            Активних_заходів=("code", "count"),
            Невиконаних=("failed_weight_flag", "sum"),
            Виконання=("performance_score", "mean")
        )
        .reset_index()
    )
    grouped["Вага_невиконання"] = grouped["Невиконаних"] / len(data) * 100
    grouped["Виконання"] = grouped["Виконання"].fillna(0).round(2)
    grouped["Вага_невиконання"] = grouped["Вага_невиконання"].fillna(0).round(2)
    return grouped.sort_values(
        ["Вага_невиконання", "Невиконаних", "Активних_заходів"],
        ascending=[False, False, False]
    )


def explode_departments(active, selected_ssp=None):
    allowed = {f"ССП {index}" for index in (selected_ssp or [])}
    rows = []
    for _, row in active.iterrows():
        departments = get_all_department_values(row)
        if not departments:
            departments = ["Не визначено"]
        for dep in departments:
            if allowed and dep not in allowed:
                continue
            item = row.to_dict()
            item["ssp_department"] = dep
            rows.append(item)
    return pd.DataFrame(rows)






def render_dashboard_table(
    table_data,
    *,
    hide_index=True,
    empty_message="Записів немає.",
    formatters=None,
    row_class_fn=None,
    height=325,
    min_width=None,
    max_cell_height=74,
    column_widths=None,
    scroll_columns=None,
    table_width=None,
    variant="analytics",
    focus_column=None,
    metric_columns=None,
    status_columns=None,
    risk_columns=None,
    delta_columns=None,
    column_groups=None,
    signal_edges=False,
    header_alignment=None,
    column_alignments=None,
    enforce_column_widths=False,
):
    """Read-only table in the Home-page visual standard.

    Short tables stretch to the full available Dashboard width. Wide tables
    retain the shared external scroll and may define narrower text columns with
    their own internal cell scroll.
    """
    try:
        frame = table_data.data if hasattr(table_data, "data") else table_data
        column_count = len(frame.columns) if isinstance(frame, pd.DataFrame) else 0
    except Exception:
        column_count = 0
    if min_width is None:
        min_width = 0 if column_count <= 8 else max(
            1180, min(3600, column_count * 118)
        )
    render_readonly_table(
        table_data,
        height=height,
        min_width=min_width,
        max_cell_height=max_cell_height,
        compact=False,
        empty_message=empty_message,
        formatters=formatters or {},
        row_class_fn=row_class_fn,
        show_index=not hide_index,
        column_widths=column_widths or {},
        scroll_columns=scroll_columns or set(),
        table_width=table_width,
        visual_style="signal",
        variant=variant,
        focus_column=focus_column,
        metric_columns=metric_columns,
        status_columns=status_columns,
        risk_columns=risk_columns,
        delta_columns=delta_columns,
        column_groups=column_groups,
        signal_edges=signal_edges,
        header_alignment=header_alignment,
        column_alignments=column_alignments,
        enforce_column_widths=enforce_column_widths,
    )


def _signal_delta_row_class(row, _total_rows):
    """Presentation-only edge from the already calculated delta; no business threshold."""
    value = pd.to_numeric(pd.Series([row.get("Зміна, в.п.")]), errors="coerce").iloc[0]
    if pd.isna(value) or float(value) == 0:
        return ""
    return "rt-row-green" if float(value) > 0 else "rt-row-red"


def _signal_risk_row_class(row, _total_rows):
    """Presentation-only edge from the canonical risk category already present in the row."""
    risk = str(row.get("Ризик") or "").strip()
    if risk in {"Критичний ризик", "Високий ризик"}:
        return "rt-row-red"
    if risk == "Середній ризик":
        return "rt-row-yellow"
    if risk == "Низький ризик":
        return "rt-row-green"
    return ""


def _period_number_to_text(period_num):
    year = int(period_num) // 10
    quarter = {1: "I", 2: "II", 3: "III", 4: "IV"}.get(int(period_num) % 10, "I")
    return f"{quarter} квартал {year} року"





# ─── Plotly theme helper ───────────────────────────────────────────────────────
CHART_COLORS = ["#005BBB", "#00A8A8", "#4D8DFF", "#FF7A45", "#1E9E57", "#F4B400", "#8A96A8", "#032A63"]

# Canonical risk palette and order live in the shared v3 risk module.
RISK_COLORS = dashboard_risk_v2.RISK_COLORS
RISK_ORDER = dashboard_risk_v2.RISK_ORDER

TRAFFIC_COLORS = {
    "🟢 У графіку": "#00A8A8",
    "🟡 Часткове виконання": "#F4B400",
    "🔴 Відстає": "#FF7A45",
    "⚪ Не оцінюється": "#8A96A8"
}

CHART_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Helvetica Neue, Arial, sans-serif", size=12, color="#61708A")
)

PLOTLY_CONFIG = {
    "displayModeBar": True,
    "displaylogo": False,
    "toImageButtonOptions": {
        "format": "png",
        "scale": 2,
    },
}


def render_no_chart_data():
    st.info("Немає даних для цього графіка за обраними параметрами.")


def _plotly_figure_has_data(fig):
    """Не дозволяє Plotly створювати порожній білий блок."""

    def _has_numeric_value(value):
        if isinstance(value, (list, tuple)):
            return any(_has_numeric_value(item) for item in value)
        if hasattr(value, "tolist") and not isinstance(value, (str, bytes)):
            return _has_numeric_value(value.tolist())
            return _has_numeric_value(value.tolist())
        try:
            number = float(value)
        except (TypeError, ValueError):
            return False
        return not pd.isna(number)

    for trace in fig.data:
        if _has_numeric_value(getattr(trace, "value", None)):
            return True
        for attribute in ("x", "y", "values", "z", "r", "theta"):
            if _has_numeric_value(getattr(trace, attribute, None)):
                return True
    return False


def render_plotly_chart(fig, **kwargs):
    """Рендерить непорожній Plotly із штатною кнопкою збереження PNG."""
    if not _plotly_figure_has_data(fig):
        render_no_chart_data()
        return False
    st.plotly_chart(fig, config=PLOTLY_CONFIG, **kwargs)
    return True


def apply_safe_plotly_layout(fig, has_legend=True):
    """Ставить легенду в безпечне положення, що не накладається на сам графік."""
    if has_legend:
        fig.update_layout(
            legend=dict(
                orientation="h",
                x=0.5,
                xanchor="center",
                y=-0.25,
                yanchor="top",
                bgcolor="rgba(0,0,0,0)",
            ),
            margin=dict(l=10, r=10, t=40, b=90),
        )
    else:
        fig.update_layout(showlegend=False)
    return fig






st.markdown("""
<style>
.dashboard-test-badge {
    display:inline-block; vertical-align:middle; margin-left:8px; padding:3px 8px;
    border-radius:999px; background:#EAF1FF; border:1px solid #BFD3F2;
    color:#005BBB; font-size:10px; font-weight:800; letter-spacing:.06em;
}
.st-key-dashboard_test_portfolio_card {
    background:#FFFFFF; border:1px solid #DCE4F0; border-left:5px solid #005BBB;
    border-radius:12px; padding:18px 18px 14px 18px; margin:16px 0 18px 0;
    box-shadow:0 2px 12px rgba(0,0,0,.035);
}
.dashboard-test-kpi-grid {display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:10px;width:100%;}
.dashboard-test-kpi {
    min-height:92px; box-sizing:border-box; background:#FFFFFF; border:1px solid #DCE4F0;
    border-radius:10px; padding:12px 12px 10px 12px; display:flex; flex-direction:column;
    justify-content:center;
}
.dashboard-test-kpi-value {font-size:26px;line-height:1;font-weight:900;color:#032A63;margin-bottom:8px;}
.dashboard-test-kpi-label {font-size:11px;line-height:1.25;font-weight:700;color:#61708A;}
.dashboard-test-mode-title {font-size:15px;font-weight:800;color:#032A63;margin:4px 0 8px 0;}
/* Streamlit segmented-control/radio fallback: four equal brand buttons, wrapping when needed. */
.st-key-dashboard_test_analytic_mode [role="radiogroup"],
.st-key-dashboard_test_analytic_mode [data-testid="stButtonGroup"] {display:flex!important;flex-wrap:wrap!important;gap:8px!important;width:100%!important;}
.st-key-dashboard_test_analytic_mode [role="radiogroup"] > label,
.st-key-dashboard_test_analytic_mode [data-testid="stButtonGroup"] > * {flex:1 1 180px!important;min-width:0!important;}
.st-key-dashboard_test_analytic_mode button {width:100%!important;background:#FFFFFF!important;border:1px solid #DCE4F0!important;color:#132238!important;}
.st-key-dashboard_test_analytic_mode button[aria-pressed="true"] {background:#005BBB!important;border-color:#005BBB!important;color:#FFFFFF!important;}
.dashboard-test-goal-card {background:#FFFFFF;border:1px solid #DCE4F0;border-left:4px solid #005BBB;border-radius:10px;padding:12px 14px;margin:8px 0 2px 0;}
.dashboard-test-goal-title {font-size:13px;font-weight:800;color:#132238;line-height:1.35;}
.dashboard-test-goal-meta {font-size:11px;color:#61708A;margin-top:4px;}
.dashboard-test-heatmap-scroll {overflow-x:auto;width:100%;border:1px solid #DCE4F0;border-radius:10px;background:#FFFFFF;}
.dashboard-test-heatmap {border-collapse:separate;border-spacing:0;min-width:100%;width:max-content;font-size:10px;}
.dashboard-test-heatmap th,.dashboard-test-heatmap td {border-right:1px solid #E3E9F2;border-bottom:1px solid #E3E9F2;padding:8px;vertical-align:top;min-width:128px;}
.dashboard-test-heatmap th {background:#F7F9FC;color:#132238;font-weight:800;position:sticky;top:0;z-index:2;}
.dashboard-test-heatmap .task-col {position:sticky;left:0;z-index:3;min-width:290px;max-width:340px;background:#FFFFFF;font-weight:700;color:#132238;}
.dashboard-test-heatmap th.task-col {z-index:4;background:#F7F9FC;}
.dashboard-test-cell-value {font-size:15px;font-weight:900;color:#132238;line-height:1;}
.dashboard-test-cell-count {font-size:9px;color:#61708A;margin-top:4px;}
.dashboard-test-statusbar {height:5px;display:flex;border-radius:999px;overflow:hidden;margin-top:7px;background:#E8EDF5;}
@media (max-width: 1200px) { .dashboard-test-kpi-grid {grid-template-columns:repeat(3,minmax(0,1fr));} }
@media (max-width: 700px) { .dashboard-test-kpi-grid {grid-template-columns:repeat(2,minmax(0,1fr));} .dashboard-test-kpi {min-height:78px;} .dashboard-test-heatmap .task-col {min-width:230px;} }
</style>
""", unsafe_allow_html=True)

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
        <div class="header-title">Аналітичний дашборд результативності стратегічного плану <span class="dashboard-test-badge">ТЕСТ</span></div>
        <div class="header-subtitle">
            Аналітична панель забезпечує комплексне представлення результатів виконання Стратегічного плану. Інфографіка та моніторингові звіти формуються за результатами проведення оцінки на основі моніторингу й оцінювання стратегічних результатів як у цілому, так і в розрізі кожного самостійного структурного підрозділу окремо.
        </div>
    </div>
</div>
""", unsafe_allow_html=True)



# ============================================================
# LOAD DATA
# ============================================================


@st.fragment
def render_presentation_export(_presentation_payload, _presentation_generated_at):
    with st.expander("📄 Завантажити презентацію у PDF"):
        st.caption(
            "PDF відтворює ті самі 7 слайдів Presentation mode і використовує "
            "той самий canonical presentation payload."
        )
        if st.button("Сформувати PDF", key="build_pres_pdf", use_container_width=True):
            with st.spinner("Формуємо PDF-презентацію..."):
                try:
                    _pdf_bytes = build_presentation_pdf(_presentation_payload)
                    if _pdf_bytes:
                        st.download_button(
                            "⬇️ Завантажити PDF",
                            data=_pdf_bytes,
                            file_name=f"presentation_{_presentation_generated_at.strftime('%Y%m%d_%H%M')}.pdf",
                            mime="application/pdf",
                            key="dl_pres_pdf",
                            use_container_width=True,
                            on_click="ignore",
                        )
                    else:
                        st.warning("Для PDF потрібен пакет `reportlab` у requirements.txt.")
                except Exception as _pdf_err:
                    show_incident(
                        _pdf_err,
                        context="Формування PDF презентаційного режиму Dashboard",
                    )


@st.fragment
def render_page_content():
    strat_df = load_strat_matrix()
    all_requests_df = load_requests()

    # Dashboard має окрему read-only модель видимості:
    # - guest / admin / super-admin бачать усю аналітику;
    # - ССП-родина за замовчуванням бачить лише свій ССП;
    # - після переходу ССП у загальний режим звуження повністю знімається.
    _dashboard_full_scope = (
        is_guest_user(current_user)
        or is_admin_user(current_user)
        or is_super_admin_user(current_user)
        or is_scope_override_active("Dashboard")
    )

    if _dashboard_full_scope:
        scoped_requests_df = all_requests_df.copy()
    else:
        scoped_requests_df = filter_requests_for_user(
            all_requests_df,
            current_user,
            ssp_columns=["department"],
            page_key="Dashboard",
        )

    requests_df = monitoring_data.measures_only(scoped_requests_df)

    measures_all = strat_df[strat_df["object_type"] == "measure"].copy()
    if not _dashboard_full_scope:
        measures_all = filter_actions_for_user(
            measures_all,
            current_user,
            page_key="Dashboard",
        )

    goals_all = strat_df[strat_df["object_type"] == "goal"].copy()
    tasks_all = strat_df[strat_df["object_type"] == "task"].copy()

    measures_all["goal_code"] = measures_all["code"].apply(get_goal_code)
    measures_all["task_code"] = measures_all["code"].apply(get_task_code)
    measures_all["strategic_goal"] = measures_all["goal_code"].map(
        goals_all.set_index("code")["name"].to_dict()
    )
    measures_all = add_deputy_by_ssp_column(measures_all)

    years_options = list(PLAN_YEARS)
    quarters_options = ["I", "II", "III", "IV"]

    department_indices_options = sorted(
        {index for _, row in measures_all.iterrows() for index in dashboard_filters_v2.main_ssp_indices(row)},
        key=lambda x: int(x) if x.isdigit() else 9999,
    )

    goal_options = sorted(
        measures_all["goal_code"].dropna().astype(str).unique().tolist(),
        key=code_sort_key,
    )
    task_options = sorted(
        measures_all["task_code"].dropna().astype(str).unique().tolist(),
        key=code_sort_key,
    )

    goal_name_map = goals_all.set_index("code")["name"].to_dict()
    task_name_map = tasks_all.set_index("code")["name"].to_dict()

    product_type_options = unique_clean_values(measures_all["product_type"])
    deputy_options = build_deputy_options(measures_all["deputy_minister_by_ssp"])
    status_options = list(core_statuses.MODEL_STATUSES)
    kpkvk_program_names = dashboard_finance_v2.load_budget_program_names()
    kpkvk_options = sorted({
        code for value in measures_all["budget_kpkvk"].unique() if value
        for code in (dashboard_finance_v2.budget_program_codes(value) or (value,))
    })


    def _budget_program_label(code):
        name = kpkvk_program_names.get(code)
        return f"{code} — {name}" if name else code


    # ============================================================
    # СПІЛЬНА ПАНЕЛЬ ВІДБОРУ
    # ============================================================

    # Shared current reporting period drives every Dashboard default.
    _default_reporting_year, _default_reporting_quarter = dashboard_periods_v2.current_reporting_period(
        requests_df
    )
    if _default_reporting_year not in years_options:
        _default_reporting_year = years_options[-1]
    _default_reporting_quarter = quarter_to_roman(_default_reporting_quarter)
    _default_range_start_period = (_default_reporting_year, "I")
    _default_range_end_period = (_default_reporting_year, _default_reporting_quarter)
    _reporting_period_options = dashboard_periods_v2.reporting_period_range(
        years_options[0], "I", years_options[-1], "IV"
    )

    _period_widget_defaults = {
        "dash_test_snapshot_year": _default_reporting_year,
        "dash_test_snapshot_quarter": _default_reporting_quarter,
        "dash_test_breakdown_start_period": _default_range_start_period,
        "dash_test_breakdown_end_period": _default_range_end_period,
        "dash_test_dynamics_start_period": _default_range_start_period,
        "dash_test_dynamics_end_period": _default_range_end_period,
        "dash_test_finance_year": _default_reporting_year,
    }
    for _period_key, _period_default in _period_widget_defaults.items():
        st.session_state.setdefault(_period_key, _period_default)

    _dash_test_common_defaults = {
        "data_source_mode": operational.MODE_CONFIRMED,
        "presentation_mode": False,
        "department_indices": [],
        "goals": [],
        "tasks": [],
        "product_types": [],
        "deputies": [],
        "statuses": [],
        "financing": [],
        "kpkvk": [],
    }
    if "dash_test_common_filters_applied_v21" not in st.session_state:
        st.session_state["dash_test_common_filters_applied_v21"] = _dash_test_common_defaults.copy()

    # Section periods have independent draft widgets and applied states.  This
    # prevents a visible draft period from changing calculations until its local
    # Apply button is pressed.
    _snapshot_period_default = {
        "year": _default_reporting_year,
        "quarter": _default_reporting_quarter,
    }
    _breakdown_period_default = {
        "start_period": _default_range_start_period,
        "end_period": _default_range_end_period,
    }
    _dynamics_period_default = {
        "start_period": _default_range_start_period,
        "end_period": _default_range_end_period,
    }
    _finance_period_default = {"year": _default_reporting_year}

    st.session_state.setdefault("dash_test_snapshot_period_applied_v1", _snapshot_period_default.copy())
    st.session_state.setdefault("dash_test_breakdown_period_applied_v1", _breakdown_period_default.copy())
    st.session_state.setdefault("dash_test_dynamics_period_applied_v1", _dynamics_period_default.copy())
    st.session_state.setdefault("dash_test_finance_period_applied_v1", _finance_period_default.copy())
    st.session_state.setdefault("dash_test_breakdown_period_error", "")
    st.session_state.setdefault("dash_test_dynamics_period_error", "")


    def _normalise_period_pair(value, fallback):
        try:
            year, quarter = value
            pair = (int(year), quarter_to_roman(quarter))
            if pair in _reporting_period_options:
                return pair
        except (TypeError, ValueError):
            pass
        return fallback


    _dashboard_common_widget_defaults = {
        "dash_test_data_source_mode": operational.MODE_CONFIRMED,
        "dash_test_presentation_mode": False,
        "dash_test_department_indices": [],
        "dash_test_goals": [],
        "dash_test_tasks": [],
        "dash_test_product_types": [],
        "dash_test_deputies": [],
        "dash_test_statuses": [],
        "dash_test_financing": [],
        "dash_test_kpkvk": [],
    }
    for _widget_key, _widget_default in _dashboard_common_widget_defaults.items():
        st.session_state.setdefault(_widget_key, _widget_default)


    def _apply_dashboard_common_filters_v21():
        """Apply only filters shared by every Dashboard section."""
        st.session_state["dash_test_common_filters_applied_v21"] = {
            "data_source_mode": st.session_state.get(
                "dash_test_data_source_mode", operational.MODE_CONFIRMED
            ),
            "presentation_mode": bool(
                st.session_state.get("dash_test_presentation_mode", False)
            ),
            "department_indices": list(
                st.session_state.get("dash_test_department_indices", []) or []
            ),
            "goals": list(st.session_state.get("dash_test_goals", []) or []),
            "tasks": list(st.session_state.get("dash_test_tasks", []) or []),
            "product_types": list(
                st.session_state.get("dash_test_product_types", []) or []
            ),
            "deputies": list(st.session_state.get("dash_test_deputies", []) or []),
            "statuses": list(st.session_state.get("dash_test_statuses", []) or []),
            "financing": list(st.session_state.get("dash_test_financing", []) or []),
            "kpkvk": list(st.session_state.get("dash_test_kpkvk", []) or []),
        }


    def _reset_dashboard_common_filters_v21():
        """Reset common filters without changing any section period."""
        st.session_state["dash_test_common_filters_applied_v21"] = _dash_test_common_defaults.copy()
        for _widget_key, _widget_default in _dashboard_common_widget_defaults.items():
            st.session_state[_widget_key] = _widget_default


    def _apply_dashboard_snapshot_period_v1():
        st.session_state["dash_test_snapshot_period_applied_v1"] = {
            "year": int(st.session_state.get("dash_test_snapshot_year", _default_reporting_year)),
            "quarter": quarter_to_roman(
                st.session_state.get("dash_test_snapshot_quarter", _default_reporting_quarter)
            ),
        }


    def _reset_dashboard_snapshot_period_v1():
        st.session_state["dash_test_snapshot_period_applied_v1"] = _snapshot_period_default.copy()
        st.session_state["dash_test_snapshot_year"] = _snapshot_period_default["year"]
        st.session_state["dash_test_snapshot_quarter"] = _snapshot_period_default["quarter"]


    def _apply_dashboard_breakdown_period_v1():
        previous = st.session_state.get(
            "dash_test_breakdown_period_applied_v1", _breakdown_period_default.copy()
        )
        start_period = _normalise_period_pair(
            st.session_state.get("dash_test_breakdown_start_period"),
            previous.get("start_period", _default_range_start_period),
        )
        end_period = _normalise_period_pair(
            st.session_state.get("dash_test_breakdown_end_period"),
            previous.get("end_period", _default_range_end_period),
        )
        try:
            dashboard_periods_v2.reporting_period_range(*start_period, *end_period)
        except ValueError:
            st.session_state["dash_test_breakdown_period_error"] = (
                "Початок періоду не може бути пізніше за кінець періоду."
            )
            return
        st.session_state["dash_test_breakdown_period_error"] = ""
        st.session_state["dash_test_breakdown_period_applied_v1"] = {
            "start_period": start_period,
            "end_period": end_period,
        }


    def _reset_dashboard_breakdown_period_v1():
        st.session_state["dash_test_breakdown_period_error"] = ""
        st.session_state["dash_test_breakdown_period_applied_v1"] = _breakdown_period_default.copy()
        st.session_state["dash_test_breakdown_start_period"] = _breakdown_period_default["start_period"]
        st.session_state["dash_test_breakdown_end_period"] = _breakdown_period_default["end_period"]


    def _apply_dashboard_dynamics_period_v1():
        previous = st.session_state.get(
            "dash_test_dynamics_period_applied_v1", _dynamics_period_default.copy()
        )
        start_period = _normalise_period_pair(
            st.session_state.get("dash_test_dynamics_start_period"),
            previous.get("start_period", _default_range_start_period),
        )
        end_period = _normalise_period_pair(
            st.session_state.get("dash_test_dynamics_end_period"),
            previous.get("end_period", _default_range_end_period),
        )
        try:
            dashboard_periods_v2.reporting_period_range(*start_period, *end_period)
        except ValueError:
            st.session_state["dash_test_dynamics_period_error"] = (
                "Початок періоду не може бути пізніше за кінець періоду."
            )
            return
        st.session_state["dash_test_dynamics_period_error"] = ""
        st.session_state["dash_test_dynamics_period_applied_v1"] = {
            "start_period": start_period,
            "end_period": end_period,
        }


    def _reset_dashboard_dynamics_period_v1():
        st.session_state["dash_test_dynamics_period_error"] = ""
        st.session_state["dash_test_dynamics_period_applied_v1"] = _dynamics_period_default.copy()
        st.session_state["dash_test_dynamics_start_period"] = _dynamics_period_default["start_period"]
        st.session_state["dash_test_dynamics_end_period"] = _dynamics_period_default["end_period"]


    def _apply_dashboard_finance_period_v1():
        st.session_state["dash_test_finance_period_applied_v1"] = {
            "year": int(st.session_state.get("dash_test_finance_year", _default_reporting_year))
        }


    def _reset_dashboard_finance_period_v1():
        st.session_state["dash_test_finance_period_applied_v1"] = _finance_period_default.copy()
        st.session_state["dash_test_finance_year"] = _finance_period_default["year"]


    with st.form("dashboard_common_filters_form_v21"):
        st.markdown(
            '<div class="filter-title">Параметри відбору</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="filter-subtitle dashboard-filter-subtitle">Основні параметри</div>',
            unsafe_allow_html=True,
        )

        fa, fb, fc, fd = st.columns([1.55, 0.9, 1.55, 1.8])

        with fa:
            st.markdown(
                '<div class="filter-field-label">Джерело даних</div>',
                unsafe_allow_html=True,
            )
            st.radio(
                "Джерело даних",
                operational.MODE_OPTIONS,
                horizontal=True,
                key="dash_test_data_source_mode",
                label_visibility="collapsed",
            )

        with fb:
            st.markdown(
                '<div class="filter-field-label">Режим презентації</div>',
                unsafe_allow_html=True,
            )
            st.toggle(
                "Режим презентації",
                key="dash_test_presentation_mode",
                label_visibility="collapsed",
            )

        with fc:
            st.markdown(
                '<div class="filter-field-label">Самостійний структурний підрозділ</div>',
                unsafe_allow_html=True,
            )
            if is_scope_lockable_user(current_user) and not is_scope_override_active("Dashboard"):
                _own_dash_test_ssp = get_user_ssp_index(current_user) or "—"
                st.markdown(
                    "<div style='min-height:43px;background:#EAF1FF;border:1px solid #BFD3F2;"
                    "border-radius:10px;padding:10px 12px;font-weight:800;color:#132238;"
                    "box-shadow:inset 0 1px 2px rgba(15,23,42,0.08);'>"
                    f"Ваш ССП: №{_own_dash_test_ssp}</div>",
                    unsafe_allow_html=True,
                )
            else:
                st.multiselect(
                    "Самостійний структурний підрозділ",
                    department_indices_options,
                    key="dash_test_department_indices",
                    placeholder="Усі підрозділи",
                    label_visibility="collapsed",
                )

        with fd:
            st.markdown(
                '<div class="filter-field-label">Стратегічна ціль</div>',
                unsafe_allow_html=True,
            )
            st.multiselect(
                "Стратегічна ціль",
                goal_options,
                format_func=lambda value: (
                    f"{value} — {strip_code_from_name(value, goal_name_map.get(value, ''))}"
                ),
                key="dash_test_goals",
                placeholder="Усі стратегічні цілі",
                label_visibility="collapsed",
            )

        with st.container(key="dashboard_additional_parameters_v20"):
            with st.expander("Додаткові параметри", expanded=False):
                g1, g2, g3 = st.columns(3)
                with g1:
                    st.markdown(
                        '<div class="filter-field-label">Завдання</div>',
                        unsafe_allow_html=True,
                    )
                    st.multiselect(
                        "Завдання",
                        task_options,
                        format_func=lambda value: (
                            f"{value} — {strip_code_from_name(value, task_name_map.get(value, ''))}"
                        ),
                        key="dash_test_tasks",
                        label_visibility="collapsed",
                    )
                with g2:
                    st.markdown(
                        '<div class="filter-field-label">Тип продукту</div>',
                        unsafe_allow_html=True,
                    )
                    st.multiselect(
                        "Тип продукту",
                        product_type_options,
                        key="dash_test_product_types",
                        label_visibility="collapsed",
                    )
                with g3:
                    st.markdown(
                        '<div class="filter-field-label">Заступник Міністра</div>',
                        unsafe_allow_html=True,
                    )
                    st.multiselect(
                        "Заступник Міністра",
                        deputy_options,
                        key="dash_test_deputies",
                        label_visibility="collapsed",
                    )

                h1, h2, h3 = st.columns(3)
                with h1:
                    st.markdown(
                        '<div class="filter-field-label">Статус виконання</div>',
                        unsafe_allow_html=True,
                    )
                    st.multiselect(
                        "Статус виконання",
                        status_options,
                        key="dash_test_statuses",
                        label_visibility="collapsed",
                    )
                with h2:
                    st.markdown(
                        '<div class="filter-field-label">Джерело фінансування</div>',
                        unsafe_allow_html=True,
                    )
                    st.multiselect(
                        "Джерело фінансування",
                        [
                            "Державний бюджет",
                            "МТД / кошти партнерів",
                            "Небюджетні / інші",
                            "Без фінансування",
                        ],
                        key="dash_test_financing",
                        label_visibility="collapsed",
                    )
                with h3:
                    st.markdown(
                        '<div class="filter-field-label">КПКВК</div>',
                        unsafe_allow_html=True,
                    )
                    st.multiselect(
                        "КПКВК",
                        kpkvk_options,
                        format_func=_budget_program_label,
                        key="dash_test_kpkvk",
                        label_visibility="collapsed",
                    )

        _apply_col, _reset_col = st.columns([1, 1])
        with _apply_col:
            st.form_submit_button(
                "Застосувати загальні фільтри",
                type="primary",
                use_container_width=True,
                on_click=_apply_dashboard_common_filters_v21,
            )
        with _reset_col:
            st.form_submit_button(
                "Скинути загальні фільтри",
                use_container_width=True,
                on_click=_reset_dashboard_common_filters_v21,
            )

    render_scope_toggle("Dashboard", current_user)

    _dash_test_applied = st.session_state.get(
        "dash_test_common_filters_applied_v21", _dash_test_common_defaults.copy()
    )
    data_source_mode = _dash_test_applied.get(
        "data_source_mode", operational.MODE_CONFIRMED
    )
    presentation_mode = bool(_dash_test_applied.get("presentation_mode", False))
    selected_department_indices = list(
        _dash_test_applied.get("department_indices", []) or []
    )
    selected_goals = list(_dash_test_applied.get("goals", []) or [])
    selected_tasks = list(_dash_test_applied.get("tasks", []) or [])
    selected_product_types = list(_dash_test_applied.get("product_types", []) or [])
    selected_deputies = list(_dash_test_applied.get("deputies", []) or [])
    selected_statuses = list(_dash_test_applied.get("statuses", []) or [])
    selected_financing = list(_dash_test_applied.get("financing", []) or [])
    selected_kpkvk = list(_dash_test_applied.get("kpkvk", []) or [])
    _snapshot_applied = st.session_state.get(
        "dash_test_snapshot_period_applied_v1", _snapshot_period_default.copy()
    )
    _breakdown_applied = st.session_state.get(
        "dash_test_breakdown_period_applied_v1", _breakdown_period_default.copy()
    )
    _dynamics_applied = st.session_state.get(
        "dash_test_dynamics_period_applied_v1", _dynamics_period_default.copy()
    )
    _finance_applied = st.session_state.get(
        "dash_test_finance_period_applied_v1", _finance_period_default.copy()
    )
    applied_snapshot_year = int(_snapshot_applied.get("year", _default_reporting_year))
    applied_snapshot_quarter = quarter_to_roman(
        _snapshot_applied.get("quarter", _default_reporting_quarter)
    )
    applied_breakdown_start_period = _normalise_period_pair(
        _breakdown_applied.get("start_period"), _default_range_start_period
    )
    applied_breakdown_end_period = _normalise_period_pair(
        _breakdown_applied.get("end_period"), _default_range_end_period
    )
    applied_dynamics_start_period = _normalise_period_pair(
        _dynamics_applied.get("start_period"), _default_range_start_period
    )
    applied_dynamics_end_period = _normalise_period_pair(
        _dynamics_applied.get("end_period"), _default_range_end_period
    )
    applied_finance_year = int(_finance_applied.get("year", _default_reporting_year))

    # Ці фільтри свідомо не входять до нової спільної панелі.
    selected_measures = []
    selected_sources = []

    if is_scope_lockable_user(current_user) and not is_scope_override_active("Dashboard"):
        _own_department_index = get_user_ssp_index(current_user)
        if _own_department_index:
            selected_department_indices = [_own_department_index]


    # ============================================================
    # ДЖЕРЕЛО ДАНИХ І РУЧНІ ЗАКРИТТЯ
    # ============================================================

    _indicator_requests_source = (
        scoped_requests_df[
            scoped_requests_df.get(
                "object_kind",
                pd.Series(index=scoped_requests_df.index, dtype=str),
            ).astype(str).str.lower().eq("indicator")
        ].copy()
        if not scoped_requests_df.empty
        else pd.DataFrame()
    )
    if data_source_mode == operational.MODE_OPERATIONAL and not _indicator_requests_source.empty:
        _indicator_requests_effective = operational.operational_indicator_rows(_indicator_requests_source)
    elif not _indicator_requests_source.empty:
        _indicator_requests_effective = _indicator_requests_source[
            _indicator_requests_source.get("approval_status", pd.Series(index=_indicator_requests_source.index, dtype=str)).astype(str).str.strip().eq("Погоджено")
        ].copy()
    else:
        _indicator_requests_effective = pd.DataFrame()

    if data_source_mode == operational.MODE_OPERATIONAL and not requests_df.empty:
        _approval_logs = operational.load_monitoring_logs()
        requests_df, _ = operational.apply_operational_mode(
            requests_df,
            logs_df=_approval_logs,
        )

    # Ручні закриття лишаються офіційною частиною обох режимів даних.
    # Один shared resolver додає реальний closeout-факт лише коли валідної
    # materialized заявки немає; статус «Виконано» ніколи не вигадується.
    requests_for_annual_mio = requests_df
    requests_df = append_confirmed_closeout_facts(requests_df, include_incomplete=True)

    if requests_df.empty:
        requests_df = pd.DataFrame(
            columns=[
                "year",
                "quarter",
                "department",
                "strat_code",
                "status",
                "numeric_value",
                "risks",
                "progress_text",
                "approval_status",
                "submitted_at",
            ]
        )


    # ============================================================
    # РОЗДІЛЬНІ ПАНЕЛІ ПЕРІОДІВ І КОНТЕКСТИ СЕКЦІЙ
    # ============================================================

    def _render_dashboard_section_intro(title, description):
        st.divider()
        st.markdown(
            f'<div class="section-title">{title}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            f'<div class="section-subtitle">{description}</div>',
            unsafe_allow_html=True,
        )


    def _render_single_period_panel():
        with st.form("dashboard_snapshot_period_form_v1"):
            st.markdown(
                '<div class="filter-subtitle dashboard-filter-subtitle">Період секції</div>',
                unsafe_allow_html=True,
            )
            year_col, quarter_col = st.columns(2)
            with year_col:
                st.markdown('<div class="filter-field-label">Рік</div>', unsafe_allow_html=True)
                st.selectbox(
                    "Рік моментного зрізу", years_options, key="dash_test_snapshot_year",
                    label_visibility="collapsed",
                )
            with quarter_col:
                st.markdown('<div class="filter-field-label">Квартал</div>', unsafe_allow_html=True)
                st.selectbox(
                    "Квартал моментного зрізу", quarters_options, key="dash_test_snapshot_quarter",
                    label_visibility="collapsed",
                )
            apply_col, reset_col = st.columns(2)
            with apply_col:
                st.form_submit_button(
                    "Застосувати параметри", type="primary", use_container_width=True,
                    on_click=_apply_dashboard_snapshot_period_v1,
                )
            with reset_col:
                st.form_submit_button(
                    "Скинути параметри", use_container_width=True,
                    on_click=_reset_dashboard_snapshot_period_v1,
                )
        st.caption(
            f"Застосовано: {applied_snapshot_quarter} кв. {applied_snapshot_year}. "
            "Зміни у полях набудуть чинності лише після «Застосувати параметри»."
        )
        return [(applied_snapshot_year, applied_snapshot_quarter)]


    def _period_option_label(value):
        year, quarter = value
        return f"{quarter} кв. {year}"


    def _render_period_range_panel(section_key, start_key, end_key, applied_start, applied_end):
        callbacks = {
            "breakdown": (
                _apply_dashboard_breakdown_period_v1,
                _reset_dashboard_breakdown_period_v1,
                "dash_test_breakdown_period_error",
            ),
            "dynamics": (
                _apply_dashboard_dynamics_period_v1,
                _reset_dashboard_dynamics_period_v1,
                "dash_test_dynamics_period_error",
            ),
        }
        apply_callback, reset_callback, error_key = callbacks[section_key]
        with st.form(f"dashboard_{section_key}_period_form_v1"):
            st.markdown(
                '<div class="filter-subtitle dashboard-filter-subtitle">Період секції</div>',
                unsafe_allow_html=True,
            )
            start_col, end_col = st.columns(2)
            with start_col:
                st.markdown('<div class="filter-field-label">Початок періоду</div>', unsafe_allow_html=True)
                st.selectbox(
                    f"Початок періоду {section_key}", _reporting_period_options,
                    format_func=_period_option_label, key=start_key, label_visibility="collapsed",
                )
            with end_col:
                st.markdown('<div class="filter-field-label">Кінець періоду</div>', unsafe_allow_html=True)
                st.selectbox(
                    f"Кінець періоду {section_key}", _reporting_period_options,
                    format_func=_period_option_label, key=end_key, label_visibility="collapsed",
                )
            apply_col, reset_col = st.columns(2)
            with apply_col:
                st.form_submit_button(
                    "Застосувати параметри", type="primary", use_container_width=True,
                    on_click=apply_callback,
                )
            with reset_col:
                st.form_submit_button(
                    "Скинути параметри", use_container_width=True,
                    on_click=reset_callback,
                )
        local_error = st.session_state.get(error_key, "")
        if local_error:
            st.error(local_error)
        st.caption(
            f"Застосовано: {_period_option_label(applied_start)} → {_period_option_label(applied_end)}. "
            "Зміни у полях набудуть чинності лише після «Застосувати параметри»."
        )
        return dashboard_periods_v2.reporting_period_range(*applied_start, *applied_end)


    def _render_finance_period_panel():
        with st.form("dashboard_finance_period_form_v1"):
            st.markdown(
                '<div class="filter-subtitle dashboard-filter-subtitle">Рік фінансування</div>',
                unsafe_allow_html=True,
            )
            st.selectbox(
                "Рік фінансування", years_options, key="dash_test_finance_year",
                label_visibility="collapsed",
            )
            apply_col, reset_col = st.columns(2)
            with apply_col:
                st.form_submit_button(
                    "Застосувати параметри", type="primary", use_container_width=True,
                    on_click=_apply_dashboard_finance_period_v1,
                )
            with reset_col:
                st.form_submit_button(
                    "Скинути параметри", use_container_width=True,
                    on_click=_reset_dashboard_finance_period_v1,
                )
            st.caption("Фінансові показники за обраний рік.")
        st.caption(
            f"Застосовано: {applied_finance_year} рік. "
            "Зміни у полі набудуть чинності лише після «Застосувати параметри»."
        )
        return applied_finance_year



    def _dashboard_structural_base(*, filter_financing=True):
        """Return the shared pre-SSP structural portfolio for Dashboard contexts."""
        return dashboard_filters_v2.filter_measures(
            measures_all,
            ssp=None,
            goals=selected_goals,
            tasks=selected_tasks,
            measure_codes=selected_measures,
            product_types=selected_product_types,
            deputies=selected_deputies,
            sources=selected_sources,
            financing=selected_financing if filter_financing else None,
            kpkvk=selected_kpkvk,
        )


    def _build_dashboard_context(pairs_for_calc, *, filter_financing=True):
        """Build one Dashboard context with a pre-SSP base portfolio.

    All content/source/status filters are applied before the SSP denominator is
    established. The optional SSP filter is then applied to the already-built
    v3 period results, so portfolio weight cannot collapse to 100% merely
    because a user selected one SSP.
    """
        base_filtered_strat = _dashboard_structural_base(filter_financing=filter_financing)
        if base_filtered_strat is None or base_filtered_strat.empty:
            return None

        pairs = sorted(
            {(int(year), quarter_to_roman(quarter)) for year, quarter in (pairs_for_calc or [])},
            key=lambda pair: core_period_number(pair[0], pair[1]),
        )
        if not pairs:
            return None

        base_period_results = dashboard_breakdowns_v2.build_period_results(
            base_filtered_strat,
            requests_df,
            pairs,
            stable_statuses=selected_statuses,
            as_of=now_kyiv(),
            period_sources=_build_period_source_overrides(pairs, ssp_filter=None),
        )
        if not base_period_results:
            return None
        period_results = (
            dashboard_breakdowns_v2.filter_results_by_ssp(base_period_results, selected_department_indices)
            if selected_department_indices
            else base_period_results
        )

        latest_key = max(period_results, key=lambda key: core_period_number(key[0], key[1]))
        latest_result = period_results[latest_key]
        active = latest_result["snapshot"].copy()
        if active.empty:
            return None
        active_period_rows = pd.concat(
            [item["snapshot"] for _, item in sorted(period_results.items(), key=lambda kv: core_period_number(kv[0][0], kv[0][1]))],
            ignore_index=True,
            sort=False,
        )
        active_raw = active_period_rows.copy()

        snapshot_label = f"Станом на {_period_number_to_text(core_period_number(*latest_key))}"
        first_key = min(period_results, key=lambda key: core_period_number(key[0], key[1]))
        dynamics_label = (
            f"{_period_number_to_text(core_period_number(*first_key))} → "
            f"{_period_number_to_text(core_period_number(*latest_key))}"
        )
        snapshot_period_number = core_period_number(*latest_key)
        snapshot_quarter_num = int(snapshot_period_number) % 10
        monitoring_ok = bool(active.get("monitoring_conducted", pd.Series([True])).iloc[0])

        total_active = int(active["code"].nunique())
        current_submitted_mask = active.get(
            "submitted_current_period",
            active.get("submitted", pd.Series(False, index=active.index)),
        ).fillna(False).astype(bool)
        submitted_count = int(current_submitted_mask.sum())
        coverage = latest_result.get("coverage")
        completion = latest_result.get("execution_by_measures")
        goal_execution = latest_result.get("execution_by_goals")
        task_progress = latest_result.get("task_scores", pd.DataFrame()).copy()
        goal_scores_shared = latest_result.get("goal_scores", pd.DataFrame()).copy()

        rsummary = latest_result.get("risk_summary", {}) or {}
        risk_share = rsummary.get("share_high_critical_risk")
        low_risk_share = rsummary.get("share_without_substantial_risk")
        risk_assessed = active[
            active.get("included_in_risk_assessment", pd.Series(False, index=active.index)).fillna(False).astype(bool)
        ].copy()
        risk_count = int(active.get("risk_level", pd.Series(index=active.index, dtype=object)).isin(dashboard_risk_v2.RISKY_LEVELS).sum())
        critical_count = int(active.get("risk_level", pd.Series(index=active.index, dtype=object)).eq("Критичний ризик").sum())
        without_data = int(active.get("missing_required_submission", pd.Series(False, index=active.index)).fillna(False).astype(bool).sum())

        status_series = active.get("status_display", pd.Series(index=active.index, dtype=object)).fillna("")
        completed_count = int(status_series.eq("Виконано").sum())
        partly_count = int(status_series.eq("Частково виконано").sum())
        not_done_count = int(status_series.eq("Не виконано").sum())
        obsolete_count = int(status_series.eq("Втратило актуальність").sum())
        not_time_count = int(status_series.eq("Не настав час").sum())
        not_counted_count = int(active.get("status", pd.Series(index=active.index, dtype=object)).eq("Не подано").sum())

        if data_source_mode == operational.MODE_OPERATIONAL:
            approved_requests_count = submitted_count
        else:
            approved_requests_count = int(
                active.get("approval_status", pd.Series(index=active.index, dtype=str)).astype(str).str.strip().eq("Погоджено").sum()
            )
        approval_metric_label = "Пройшли координатора" if data_source_mode == operational.MODE_OPERATIONAL else "Погоджено"

        conclusion = dashboard_risk_v2.management_conclusion(
            active,
            execution_by_measures=completion,
            execution_by_goals=goal_execution,
            coverage=coverage,
        )
        conclusion_title = conclusion["title"]
        conclusion_text = conclusion["explanation"]
        conclusion_badge = {
            "high": "risk-high", "medium": "risk-medium", "low": "risk-low", "neutral": "risk-neutral"
        }.get(conclusion.get("severity"), "risk-neutral")

        status_order = ["Виконано", "Частково виконано", "Не виконано", "Не подано", "Не настав час", "Втратило актуальність", "Не визначено"]
        status_counts = (
            active.assign(_status_chart=active.get("status", status_series).where(~active.get("missing_required_submission", pd.Series(False, index=active.index)).fillna(False), "Не подано"))
            .groupby("_status_chart").size().reindex(status_order, fill_value=0).reset_index(name="Кількість").rename(columns={"_status_chart": "status_display"})
        )
        status_counts = status_counts[status_counts["Кількість"] > 0]
        risk_counts = (
            active[active.get("risk_level", pd.Series(index=active.index, dtype=object)).notna()]
            .groupby("risk_level").size().reset_index(name="Кількість").rename(columns={"risk_level": "auto_risk"})
        )

        goal_progress = goal_scores_shared.rename(columns={
            "goal_name": "strategic_goal",
            "by_tasks": "Виконання",
            "total_measure_count": "Активних_заходів",
            "coverage": "Покриття_%",
        }).copy()
        if not goal_progress.empty:
            goal_progress["Покриття"] = (
                goal_progress["Покриття_%"] / 100.0 * goal_progress["Активних_заходів"]
            ).round().fillna(0).astype(int)
            goal_progress["Ризикових"] = 0
            goal_progress["Середній_ризик"] = pd.NA
            goal_progress["За_заходами"] = goal_scores_shared["by_measures"].values
            goal_progress["За_завданнями"] = goal_scores_shared["by_tasks"].values

        plan_comparison = dashboard_breakdowns_v2.aggregate_plan(period_results)
        goal_comparison = dashboard_breakdowns_v2.aggregate_objects(period_results, object_type="goal")
        task_comparison = dashboard_breakdowns_v2.aggregate_objects(period_results, object_type="task")
        ssp_comparison = dashboard_breakdowns_v2.ssp_summary(
            period_results, selected_department_indices, base_results=base_period_results
        )
        deputy_comparison = dashboard_breakdowns_v2.deputy_summary(period_results, selected_deputies)
        dynamics_shared = dashboard_breakdowns_v2.dynamics_frame(period_results)
        dep_active = explode_departments(active, selected_department_indices)
        forecast_rows = dep_active.assign(department=dep_active.get("ssp_department"))
        execution_forecast_matrix = dashboard_breakdowns_v2.execution_forecast_matrix(forecast_rows)
        execution_forecast_diagnostics = dashboard_breakdowns_v2.execution_forecast_diagnostics(forecast_rows)
        if not dep_active.empty:
            dep_progress = (
                dep_active.groupby("ssp_department", dropna=False)
                .agg(
                    Активних_заходів=("code", "nunique"),
                    Виконання=("execution_score", "mean"),
                    Подано=("submitted", "sum"),
                    Ризикових=("risk_level", lambda values: values.isin(dashboard_risk_v2.RISKY_LEVELS).sum()),
                    Критичних=("risk_level", lambda values: values.eq("Критичний ризик").sum()),
                ).reset_index()
            )
            dep_progress["Виконання"] = pd.to_numeric(dep_progress["Виконання"], errors="coerce").round(2)
            dep_progress["Покриття_%"] = (dep_progress["Подано"] / dep_progress["Активних_заходів"] * 100.0).round(2)
            dep_progress["Середній_ризик"] = pd.NA
            dep_progress["Середній_темп"] = pd.NA
        else:
            dep_progress = pd.DataFrame()

        return {
            "pairs_for_calc": list(pairs),
            "base_period_results": base_period_results,
            "period_results": period_results, "active_raw": active_raw, "active_period_rows": active_period_rows,
            "active": active, "snapshot_label": snapshot_label, "dynamics_label": dynamics_label,
            "snapshot_period_number": snapshot_period_number, "snapshot_quarter_num": snapshot_quarter_num,
            "monitoring_conducted": monitoring_ok,
            "total_active": total_active, "submitted_count": submitted_count, "coverage": coverage,
            "completion": completion, "goal_execution": goal_execution,
            "risk_assessed": risk_assessed, "risk_count": risk_count, "critical_count": critical_count,
            "risk_share": risk_share, "low_risk_share": low_risk_share, "without_data": without_data,
            "completed_count": completed_count, "partly_count": partly_count, "not_done_count": not_done_count,
            "obsolete_count": obsolete_count, "not_time_count": not_time_count,
            "approved_requests_count": approved_requests_count, "approval_metric_label": approval_metric_label,
            "not_counted_count": not_counted_count, "conclusion_title": conclusion_title,
            "conclusion_text": conclusion_text, "conclusion_badge": conclusion_badge,
            "period_label": snapshot_label, "status_counts": status_counts, "risk_counts": risk_counts,
            "goal_progress": goal_progress, "task_progress": task_progress,
            "dep_active": dep_active, "dep_progress": dep_progress,
            "plan_comparison": plan_comparison, "goal_comparison": goal_comparison,
            "task_comparison": task_comparison, "ssp_comparison": ssp_comparison,
            "deputy_comparison": deputy_comparison, "dynamics_shared": dynamics_shared,
            "execution_forecast_matrix": execution_forecast_matrix,
            "execution_forecast_diagnostics": execution_forecast_diagnostics,
        }

    def _activate_dashboard_context(context):
        if context:
            globals().update(context)


    def _finance_selected_year(years):
        """Останній обраний рік є однозначним роком фінансових сум."""
        parsed = []
        for value in years or []:
            try:
                parsed.append(int(value))
            except (TypeError, ValueError):
                continue
        return max(parsed) if parsed else 2026


    def _finance_numeric(value):
        number = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        if pd.isna(number):
            return None
        return float(number)


    def _finance_amount_text(value, digits=6):
        """Форматує суму лише після підсумовування, не округлюючи джерельні дані."""
        number = _finance_numeric(value)
        if number is None:
            return "—"
        text = f"{number:.{digits}f}".rstrip("0").rstrip(".")
        return text.replace("-", "−")


    def _prepare_dashboard_finance_measures(active_rows, year, *, annual_results=False):
        """UI adapter over ``core.dashboard_finance``; one row per measure/year."""
        if active_rows is None or active_rows.empty or "code" not in active_rows.columns:
            return pd.DataFrame()
        data = active_rows.drop_duplicates(subset=["code"], keep="last").copy()
        finance_index = dashboard_finance_v2.core_finance.load_financing_data()
        data = dashboard_finance_v2.annual_finance_scope(data, int(year), finance_index)
        if annual_results and not data.empty:
            mio_requests = append_confirmed_closeout_facts(requests_for_annual_mio, include_incomplete=False)
            rv = build_rv_measures_table(strat_df, exclude_locked_periods(mio_requests), int(year))
            annual_scores = rv.set_index("Захід")["Бал · РІК"] if not rv.empty else pd.Series(dtype=object)
            data["annual_execution_score"] = data["code"].map(annual_scores).map(
                dashboard_finance_v2.core_finance.annual_score_percent
            )
        shared_fin = dashboard_finance_v2.build_finance_frame(data, int(year), finance_index)
        if selected_financing and not shared_fin.empty:
            selected_sources = set(selected_financing)
            shared_fin = shared_fin[shared_fin["finance_categories"].map(
                lambda categories: bool(selected_sources.intersection(categories))
            )]
        if selected_kpkvk and not shared_fin.empty:
            selected_programs = set(selected_kpkvk)
            raw_by_code = data.set_index("code")["budget_kpkvk"]
            shared_fin = shared_fin[shared_fin.apply(
                lambda row: bool(selected_programs.intersection({
                    row["kpkvk"], *dashboard_finance_v2.budget_program_codes(row["kpkvk"]),
                    raw_by_code.get(row["code"], ""),
                })), axis=1,
            )].copy()
        if shared_fin.empty:
            return pd.DataFrame()
        fin_map = shared_fin.set_index("code", drop=False)
        prepared = []
        for _, row in data.iterrows():
            code = clean(row.get("code"))
            if code not in fin_map.index:
                continue
            fin = fin_map.loc[code]
            if isinstance(fin, pd.DataFrame):
                fin = fin.iloc[-1]
            item = row.to_dict()
            categories = fin.get("finance_categories") if isinstance(fin.get("finance_categories"), list) else [dashboard_finance_v2.SOURCE_NONE]
            item.update({
                "_finance_year": int(year),
                "_finance_kpkvk": clean(fin.get("kpkvk")),
                "_finance_other_source": clean(fin.get("other_source")),
                "_finance_plan_bln": fin.get("plan_bln"),
                "_finance_fact_bln": fin.get("fact_bln"),
                "_finance_plan_review": fin.get("plan_review"),
                "_finance_execution_pct": fin.get("financial_execution_pct"),
                "_finance_state_pct": fin.get("execution_score"),
                "_finance_elasticity": fin.get("elasticity"),
                "_finance_other_plan_bln": fin.get("other_plan_bln"),
                "_finance_other_fact_bln": fin.get("other_fact_bln"),
                "_finance_other_pct": fin.get("other_financial_execution_pct"),
                "_finance_other_elasticity": fin.get("other_elasticity"),
                "_finance_other_note": fin.get("other_plan_note"),
                "_finance_has_state_budget": dashboard_finance_v2.SOURCE_STATE in categories,
                "_finance_types": categories,
            })
            prepared.append(item)
        return pd.DataFrame(prepared)

    def _finance_group_rows(fin_measures, key):
        if fin_measures is None or fin_measures.empty:
            return pd.DataFrame()
        if key == "state":
            mask = fin_measures["_finance_has_state_budget"].fillna(False).astype(bool)
        elif key == "mtd":
            mask = fin_measures["_finance_types"].apply(
                lambda values: isinstance(values, list) and "МТД / кошти партнерів" in values
            )
        elif key == "other":
            mask = fin_measures["_finance_types"].apply(
                lambda values: isinstance(values, list) and "Небюджетні / інші" in values
            )
        elif key == "none":
            mask = fin_measures["_finance_types"].apply(
                lambda values: isinstance(values, list) and values == ["Без фінансування"]
            )
        elif key == "budget":
            mask = pd.to_numeric(fin_measures["_finance_plan_bln"], errors="coerce").notna()
        else:
            return fin_measures.iloc[0:0].copy()
        return fin_measures.loc[mask].drop_duplicates(subset=["code"], keep="last").copy()


    def _finance_detail_display(rows, year, category=None):
        if rows is None or rows.empty:
            return pd.DataFrame()
        display = pd.DataFrame({
            "Код": rows.get("code", ""),
            "Захід": rows.get("name", ""),
            "Головний ССП": rows.get("department", ""),
            "Статус виконання": rows.get("status_display", ""),
            "КПКВК": rows.get("_finance_kpkvk", ""),
            f"ДБ · План {year}, млрд грн": rows.get("_finance_plan_bln", pd.Series(index=rows.index, dtype=float)).apply(_finance_amount_text),
            f"ДБ · Факт {year}, млрд грн": rows.get("_finance_fact_bln", pd.Series(index=rows.index, dtype=float)).apply(_finance_amount_text),
            "ДБ · % фінансового виконання": rows.get("_finance_execution_pct", pd.Series(index=rows.index, dtype=float)).apply(
                lambda value: f"{float(value):.2f}%" if _finance_numeric(value) is not None else "—"
            ),
            "Стан виконання заходу, %": rows.get("_finance_state_pct", pd.Series(index=rows.index, dtype=object)).apply(
                lambda value: f"{float(value):.2f}%" if _finance_numeric(value) is not None else (clean(value) or "—")
            ),
            "ДБ · Коефіцієнт еластичності": rows.get("_finance_elasticity", pd.Series(index=rows.index, dtype=float)).apply(
                lambda value: f"{float(value):.4f}" if _finance_numeric(value) is not None else "—"
            ),
        })
        if category in {"mtd", "other"}:
            display = display.drop(columns=[col for col in display if col.startswith("ДБ ·") or col == "КПКВК"])
        if category not in {"state", "budget", "none"}:
            display["МТД та інші · Джерело"] = rows["_finance_other_source"]
            display[f"МТД та інші · План {year}, млрд грн"] = rows["_finance_other_plan_bln"].map(_finance_amount_text)
            display[f"МТД та інші · Факт {year}, млрд грн"] = rows["_finance_other_fact_bln"].map(_finance_amount_text)
            display["МТД та інші · % фінансового виконання"] = rows["_finance_other_pct"].map(
                lambda value: f"{value:.2f}%" if _finance_numeric(value) is not None else "—"
            )
            display["МТД та інші · Коефіцієнт еластичності"] = rows["_finance_other_elasticity"].map(
                lambda value: f"{value:.4f}" if _finance_numeric(value) is not None else "—"
            )
            display["МТД та інші · Примітка до плану"] = rows["_finance_other_note"]
        return display


    def _format_summary_number(value, digits=1):
        number = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        if pd.isna(number):
            return "н/д"
        rounded = round(float(number), digits)
        if digits == 0:
            return str(int(round(rounded)))
        text = f"{rounded:.{digits}f}"
        return text.rstrip("0").rstrip(".").replace("-", "−")


    def _format_percent(value, digits=1):
        """Display a percentage while keeping missing values free of a percent suffix."""
        number = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        if pd.isna(number):
            return "н/д"
        return f"{_format_summary_number(number, digits)}%"


    def _format_table_number(value, digits=2):
        """Display-only numeric formatter; raw calculation frames stay numeric."""
        number = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        if pd.isna(number):
            return "—"
        text = f"{float(number):.{digits}f}".rstrip("0").rstrip(".")
        return text.replace("-", "−")


    _DASHBOARD_SOURCE_LABELS = tuple(dict.fromkeys([
        *CANONICAL_NPA_DOCUMENTS,
        *get_source_options(),
    ]))


    def _dashboard_source_match_key(value):
        """Presentation-only tolerant key for the existing canonical source dictionaries."""
        normalized = normalize_for_match(clean(value))
        return re.sub(r'["“”«»]', "", normalized)


    def _dashboard_source_display(value):
        """Show exact canonical document names instead of raw numbering/quotes/prefixes."""
        raw = clean(value)
        if not raw:
            return "—"
        normalized = _dashboard_source_match_key(raw)
        if not normalized:
            return raw

        matches = []
        for label in _DASHBOARD_SOURCE_LABELS:
            label_key = _dashboard_source_match_key(label)
            if not label_key:
                continue
            position = normalized.find(label_key)
            if position >= 0:
                matches.append((position, -len(label_key), label))

        if not matches:
            return raw

        matches.sort()
        ordered = []
        for _, _, label in matches:
            if label not in ordered:
                ordered.append(label)
        return "; ".join(ordered)


    def _task_chart_label(task_code, task_name, limit=58):
        clean_name = strip_code_from_name(task_code, task_name)
        return f"{clean(task_code)} — {_short_summary_label(clean_name, limit)}"


    def _goal_change_label(goal_code, goal_name, limit=62):
        clean_name = strip_code_from_name(goal_code, goal_name)
        return f"{clean(goal_code)} — {_short_summary_label(clean_name, limit)}"


    def _short_summary_label(value, limit=88):
        text = re.sub(r"\s+", " ", "" if value is None else str(value)).strip()
        if len(text) <= limit:
            return text
        return f"{text[:limit - 1].rstrip()}…"


    def _render_section_summary(title, text, *, badge="", metrics=None, tone="neutral"):
        metrics = metrics or []
        safe_title = escape(str(title))
        safe_text = escape(str(text))
        safe_badge = escape(str(badge)) if badge else ""
        badge_html = (
            f'<span class="section-summary-badge">{safe_badge}</span>'
            if safe_badge else ""
        )
        metrics_html = "".join(
            f'<span class="section-summary-chip">{escape(str(item))}</span>'
            for item in metrics
        )
        metrics_block = (
            f'<div class="section-summary-metrics">{metrics_html}</div>'
            if metrics_html else ""
        )
        summary_html = (
            f'<div class="section-summary section-summary-{tone}">'
            f'<div class="section-summary-head">'
            f'<div class="section-summary-title">{safe_title}</div>'
            f'{badge_html}'
            f'</div>'
            f'<div class="section-summary-text">{safe_text}</div>'
            f'{metrics_block}'
            f'</div>'
        )
        st.markdown(summary_html, unsafe_allow_html=True)


    def _high_risk_groups(data, group_cols):
        """Latest-quarter high/critical groups split by numeric vs qualitative signal."""
        columns = list(group_cols) + [
            "risk_measure_count",
            "numeric_forecast_count",
            "qualitative_risk_count",
            "average_forecast_attainment_numeric",
            "average_pace_sufficiency_numeric",
        ]
        if data is None or data.empty:
            return pd.DataFrame(columns=columns)
        assessed = data[
            data.get("risk_level", pd.Series(index=data.index, dtype=object)).isin(
                dashboard_risk_v2.RISKY_LEVELS
            )
        ].copy()
        if assessed.empty:
            return pd.DataFrame(columns=columns)

        assessed["_forecast"] = pd.to_numeric(
            assessed.get("forecast_attainment_pct"), errors="coerce"
        )
        assessed["_pace"] = pd.to_numeric(
            assessed.get("pace_sufficiency_pct"), errors="coerce"
        )
        assessed["_has_numeric_forecast"] = assessed["_forecast"].notna()

        grouped = (
            assessed.groupby(group_cols, dropna=False)
            .agg(
                risk_measure_count=("code", "nunique"),
                numeric_forecast_count=("_has_numeric_forecast", "sum"),
                average_forecast_attainment_numeric=("_forecast", "mean"),
                average_pace_sufficiency_numeric=("_pace", "mean"),
            )
            .reset_index()
        )
        grouped["numeric_forecast_count"] = pd.to_numeric(
            grouped["numeric_forecast_count"], errors="coerce"
        ).fillna(0).astype(int)
        grouped["risk_measure_count"] = pd.to_numeric(
            grouped["risk_measure_count"], errors="coerce"
        ).fillna(0).astype(int)
        grouped["qualitative_risk_count"] = (
            grouped["risk_measure_count"] - grouped["numeric_forecast_count"]
        ).clip(lower=0).astype(int)
        return grouped.sort_values(
            ["average_forecast_attainment_numeric", "risk_measure_count"],
            ascending=[True, False],
            na_position="last",
        )


    def _high_risk_insight_text(subject, row):
        """Management text for numeric-only, qualitative-only and mixed risk groups."""
        risk_count = int(row.get("risk_measure_count") or 0)
        numeric_count = int(row.get("numeric_forecast_count") or 0)
        qualitative_count = int(row.get("qualitative_risk_count") or 0)
        forecast = row.get("average_forecast_attainment_numeric")
        pace = row.get("average_pace_sufficiency_numeric")

        if numeric_count and qualitative_count:
            text = (
                f"{subject}: {risk_count} ризикових заходів, із них числовий прогноз "
                f"доступний для {numeric_count}. Середнє прогнозоване досягнення "
                f"числових заходів — {_format_percent(forecast)}"
            )
            if pd.notna(pd.to_numeric(pd.Series([pace]), errors="coerce").iloc[0]):
                text += f"; достатність темпу — {_format_percent(pace)} від необхідного темпу"
            return text + "."

        if numeric_count:
            text = (
                f"{subject}: {risk_count} заходів із високим/критичним ризиком. "
                f"Для {numeric_count} числових заходів середнє прогнозоване досягнення "
                f"річного плану — {_format_percent(forecast)}"
            )
            if pd.notna(pd.to_numeric(pd.Series([pace]), errors="coerce").iloc[0]):
                text += f"; достатність темпу — {_format_percent(pace)} від необхідного темпу"
            return text + "."

        return (
            f"{subject}: {risk_count} заходів із високим/критичним ризиком. "
            "Сигнал сформовано за якісними статусами виконання; числовий прогноз "
            "для цих заходів не застосовується."
        )


    def _missing_data_by_department(active, selected_ssp=None):
        """Rank main SSPs by active measures missing the current-quarter submission."""
        columns = ["ssp_department", "Заходів_без_даних"]
        if active is None or active.empty:
            return pd.DataFrame(columns=columns)

        departments = explode_departments(active, selected_ssp)
        if departments.empty or "missing_required_submission" not in departments.columns:
            return pd.DataFrame(columns=columns)

        missing_mask = departments["missing_required_submission"].fillna(False).astype(bool)
        missing = departments[missing_mask].copy()
        if missing.empty:
            return pd.DataFrame(columns=columns)

        return (
            missing
            .drop_duplicates(subset=["ssp_department", "code"])
            .groupby("ssp_department", dropna=False)["code"]
            .nunique()
            .reset_index(name="Заходів_без_даних")
            .sort_values(
                ["Заходів_без_даних", "ssp_department"],
                ascending=[False, True],
            )
        )


    def _goal_quarter_drop_signals(year, quarter, minimum_drop=10.0):
        """Material goal-level drops from two shared consecutive snapshots."""
        columns = [
            "goal_code", "strategic_goal", "Попереднє_виконання",
            "Поточне_виконання", "Падіння_вп",
        ]
        q_num = quarter_to_number(quarter)
        if q_num <= 1:
            return pd.DataFrame(columns=columns)
        prev_q = {1: "I", 2: "II", 3: "III", 4: "IV"}[q_num - 1]
        filtered_strat = dashboard_filters_v2.filter_measures(
            measures_all,
            ssp=selected_department_indices, goals=selected_goals, tasks=selected_tasks,
            measure_codes=selected_measures, product_types=selected_product_types,
            deputies=selected_deputies, sources=selected_sources, financing=selected_financing,
            kpkvk=selected_kpkvk,
        )
        if filtered_strat.empty:
            return pd.DataFrame(columns=columns)
        pairs = [(int(year), prev_q), (int(year), quarter_to_roman(quarter))]
        results = dashboard_breakdowns_v2.build_period_results(
            filtered_strat, requests_df, pairs, stable_statuses=selected_statuses,
            as_of=now_kyiv(),
            period_sources=_build_period_source_overrides(pairs, ssp_filter=selected_department_indices),
        )
        comparison = dashboard_breakdowns_v2.aggregate_objects(results, object_type="goal")
        if comparison.empty:
            return pd.DataFrame(columns=columns)
        comparison = comparison.rename(columns={
            "goal_name": "strategic_goal",
            "latest_by_tasks": "Поточне_виконання",
            "change_by_tasks": "_change",
        })
        comparison["Попереднє_виконання"] = pd.to_numeric(
            comparison["Поточне_виконання"], errors="coerce"
        ) - pd.to_numeric(comparison["_change"], errors="coerce")
        comparison["Падіння_вп"] = -pd.to_numeric(comparison["_change"], errors="coerce")
        comparison = comparison[comparison["Падіння_вп"] >= float(minimum_drop)].copy()
        if comparison.empty:
            return pd.DataFrame(columns=columns)
        return comparison[columns].sort_values("Падіння_вп", ascending=False)


    def _build_period_source_overrides(pairs, *, ssp_filter=None):
        """Thin page adapter over the shared immutable v3 period-source resolver."""
        return dashboard_sources_v3.build_period_source_overrides(
            pairs,
            operational_mode=data_source_mode == operational.MODE_OPERATIONAL,
            ssp=ssp_filter,
            goals=selected_goals,
            tasks=selected_tasks,
            measure_codes=selected_measures,
            product_types=selected_product_types,
            deputies=selected_deputies,
            sources=selected_sources,
            financing=selected_financing,
            kpkvk=selected_kpkvk,
        )



    def _build_matrix_snapshot(pairs_for_calc):
        """Build the canonical matrix snapshot without the global status cohort.

    The matrix must describe the full structural portfolio for the applied
    year/quarter. It therefore shares Dashboard structure/source/scope plumbing
    but deliberately passes no ``stable_statuses`` to the canonical period
    builder. No execution or status formula is reimplemented here.
    """
        base_filtered_strat = _dashboard_structural_base()
        if base_filtered_strat is None or base_filtered_strat.empty:
            return pd.DataFrame()

        pairs = sorted(
            {(int(year), quarter_to_roman(quarter)) for year, quarter in (pairs_for_calc or [])},
            key=lambda pair: core_period_number(pair[0], pair[1]),
        )
        if not pairs:
            return pd.DataFrame()

        base_period_results = dashboard_breakdowns_v2.build_period_results(
            base_filtered_strat,
            requests_df,
            pairs,
            stable_statuses=None,
            as_of=now_kyiv(),
            period_sources=_build_period_source_overrides(pairs, ssp_filter=None),
        )
        if not base_period_results:
            return pd.DataFrame()

        period_results = (
            dashboard_breakdowns_v2.filter_results_by_ssp(base_period_results, selected_department_indices)
            if selected_department_indices
            else base_period_results
        )
        if not period_results:
            return pd.DataFrame()
        latest_key = max(period_results, key=lambda key: core_period_number(key[0], key[1]))
        latest = period_results[latest_key].get("snapshot")
        return latest.copy() if latest is not None else pd.DataFrame()


    def _build_finance_context(finance_year):
        """Annual finance plus latest valid monitoring state inside the selected year."""
        latest_pair = dashboard_periods_v2.latest_reporting_period_in_year(requests_df, int(finance_year))
        context = _build_dashboard_context([latest_pair], filter_financing=False) if latest_pair is not None else None
        if selected_statuses:
            if context is not None:
                context["finance_reporting_pair"] = latest_pair
            return context

        filtered_strat = dashboard_filters_v2.filter_measures(
            measures_all,
            ssp=selected_department_indices,
            goals=selected_goals,
            tasks=selected_tasks,
            measure_codes=selected_measures,
            product_types=selected_product_types,
            deputies=selected_deputies,
            sources=selected_sources,
            kpkvk=selected_kpkvk,
        )
        if filtered_strat is None or filtered_strat.empty:
            return None
        annual_rows = filtered_strat.drop_duplicates(subset=["code"], keep="first").copy()
        annual_rows["execution_score"] = pd.NA
        annual_rows["performance_score"] = pd.NA
        annual_rows["status"] = "н/д"
        annual_rows["status_display"] = "н/д"
        annual_rows["submitted"] = False
        annual_rows["risk_level"] = None
        annual_rows["goal_code"] = annual_rows.get("parent_goal_code", "")
        annual_rows["strategic_goal"] = annual_rows.get("parent_goal_name", "")
        annual_rows["department"] = annual_rows.get("resp_main", annual_rows.get("department", ""))
        if context is not None:
            report = context["active"].drop_duplicates("code").set_index("code")
            for col in ("execution_score", "performance_score", "status", "status_display", "submitted", "risk_level"):
                if col in report:
                    annual_rows[col] = annual_rows["code"].map(report[col]).combine_first(annual_rows[col])
        return {
            "active": annual_rows,
            "active_period_rows": pd.DataFrame(),
            "finance_reporting_pair": latest_pair if context is not None else None,
            "snapshot_label": f"{int(finance_year)} рік",
        }


    # Structural portfolio: same Dashboard filters, deliberately without period/status semantics.
    _structural_portfolio = dashboard_portfolio_v1.structural_portfolio(
        measures_all,
        ssp=selected_department_indices,
        goals=selected_goals,
        tasks=selected_tasks,
        measure_codes=selected_measures,
        product_types=selected_product_types,
        deputies=selected_deputies,
        sources=selected_sources,
        financing=selected_financing,
        kpkvk=selected_kpkvk,
    )
    _portfolio_summary = dashboard_portfolio_v1.build_portfolio_summary(_structural_portfolio)
    _portfolio_goal_sections = dashboard_portfolio_v1.goal_sections(_structural_portfolio)


    # KPI tiles stay stable; controls are isolated in a Streamlit fragment.
    # All navigator rows originate from the same structural cohort as the KPIs.
    _portfolio_navigation = dashboard_portfolio_v1.build_portfolio_navigation(_structural_portfolio)
    render_portfolio_overview(_portfolio_summary, _portfolio_navigation)


    _snapshot_description = "Що маємо на кінець обраного кварталу?"
    _breakdown_description = "Де виконання вище, а де нижче за обраний період?"
    _dynamics_description = "Як змінювалися результати від кварталу до кварталу?"
    _finance_description = "Фінансові показники за обраний рік."

    MODE_SNAPSHOT = "Стан виконання"
    MODE_BREAKDOWN = "Порівняння результатів"
    MODE_DYNAMICS = "Динаміка виконання"
    MODE_FINANCE = "Фінансування"
    ANALYTIC_MODES = [MODE_SNAPSHOT, MODE_BREAKDOWN, MODE_DYNAMICS, MODE_FINANCE]

    if presentation_mode:
        active_analytic_mode = MODE_SNAPSHOT
        st.caption("Режим презентації використовує канонічний моментний зріз «Стан виконання».")
    else:
        st.markdown('<div class="dashboard-test-mode-title">Аналітичний режим</div>', unsafe_allow_html=True)
        if hasattr(st, "segmented_control"):
            active_analytic_mode = st.segmented_control(
                "Аналітичний режим", ANALYTIC_MODES, default=MODE_SNAPSHOT,
                key="dashboard_test_analytic_mode", label_visibility="collapsed",
            )
        else:
            active_analytic_mode = st.radio(
                "Аналітичний режим", ANALYTIC_MODES, horizontal=True, index=0,
                key="dashboard_test_analytic_mode", label_visibility="collapsed",
            )
        active_analytic_mode = active_analytic_mode or MODE_SNAPSHOT

    snapshot_context = breakdown_context = dynamics_context = finance_context = None
    snapshot_content = breakdown_content = dynamics_content = finance_content = None

    if presentation_mode:
        _render_dashboard_section_intro(MODE_SNAPSHOT, _snapshot_description)
        snapshot_pairs = _render_single_period_panel()
        snapshot_context = _build_dashboard_context(snapshot_pairs)
        if snapshot_context is None:
            st.warning("Немає заходів, що відповідають усім застосованим параметрам відбору.")
            return
        _activate_dashboard_context(snapshot_context)
        selected_years = [snapshot_pairs[0][0]]
        selected_quarters = [snapshot_pairs[0][1]]
    else:
        if active_analytic_mode == MODE_SNAPSHOT:
            _render_dashboard_section_intro(MODE_SNAPSHOT, _snapshot_description)
            snapshot_pairs = _render_single_period_panel()
            snapshot_content = st.container(key="dashboard_test_snapshot_content")
            snapshot_context = _build_dashboard_context(snapshot_pairs)
            active_context, active_container = snapshot_context, snapshot_content
        elif active_analytic_mode == MODE_BREAKDOWN:
            _render_dashboard_section_intro(MODE_BREAKDOWN, _breakdown_description)
            breakdown_pairs = _render_period_range_panel(
                "breakdown", "dash_test_breakdown_start_period", "dash_test_breakdown_end_period",
                applied_breakdown_start_period, applied_breakdown_end_period,
            )
            breakdown_content = st.container(key="dashboard_test_breakdown_content")
            breakdown_context = _build_dashboard_context(breakdown_pairs)
            active_context, active_container = breakdown_context, breakdown_content
        elif active_analytic_mode == MODE_DYNAMICS:
            _render_dashboard_section_intro(MODE_DYNAMICS, _dynamics_description)
            dynamics_pairs = _render_period_range_panel(
                "dynamics", "dash_test_dynamics_start_period", "dash_test_dynamics_end_period",
                applied_dynamics_start_period, applied_dynamics_end_period,
            )
            dynamics_content = st.container(key="dashboard_test_dynamics_content")
            dynamics_context = _build_dashboard_context(dynamics_pairs)
            active_context, active_container = dynamics_context, dynamics_content
        else:
            _render_dashboard_section_intro(MODE_FINANCE, _finance_description)
            selected_finance_year = _render_finance_period_panel()
            finance_content = st.container(key="dashboard_test_finance_content")
            finance_context = _build_finance_context(selected_finance_year)
            active_context, active_container = finance_context, finance_content

        if active_context is None:
            with active_container:
                st.warning("Немає заходів, що відповідають усім застосованим параметрам відбору.")

        # Presentation-only variables remain defined without building a snapshot context.
        selected_years = [applied_snapshot_year]
        selected_quarters = [applied_snapshot_quarter]

    snapshot_monitoring_available = bool(
        snapshot_context is not None and snapshot_context.get("monitoring_conducted", True)
    )
    if snapshot_context is not None and not snapshot_monitoring_available:
        _now = now_kyiv()
        _calendar_period = (_now.year, (_now.month - 1) // 3 + 1)
        _selected_period = (applied_snapshot_year, core_quarter_to_number_strict(applied_snapshot_quarter))
        _monitoring_notice = (
            "Звітний період ще не настав." if _selected_period > _calendar_period
            else "Моніторинг у цьому періоді не проводився."
        )
        if presentation_mode:
            st.info(_monitoring_notice)
            return
        with snapshot_content:
            st.info(_monitoring_notice)

    # ============================================================
    # PRESENTATION MODE — PowerPoint-style slides
    # ============================================================

    if presentation_mode:
        # Presentation data is prepared ONCE below. Both the browser renderer and
        # PDF renderer consume the same canonical payload.
        _presentation_generated_at = now_kyiv()
        verdict_class = {
            "risk-high": "high",
            "risk-medium": "medium",
            "risk-low": "low",
            "risk-neutral": "medium",
        }[conclusion_badge]
        verdict_emoji = {
            "risk-high": "🔴",
            "risk-medium": "🟡",
            "risk-low": "🟢",
            "risk-neutral": "ℹ️",
        }[conclusion_badge]

        # ── Slide 4: strategic goals (presentation-only shaping, no recalculation)
        _pres_goal_rows = []
        if not goal_progress.empty:
            gp_sorted = goal_progress.copy()
            gp_sorted["_goal_sort"] = gp_sorted["goal_code"].apply(code_sort_key)
            gp_sorted = gp_sorted.sort_values("_goal_sort")
            for _, gr in gp_sorted.iterrows():
                raw_pct = pd.to_numeric(pd.Series([gr["Виконання"]]), errors="coerce").iloc[0]
                if pd.isna(raw_pct):
                    pct = 0.0
                    pct_label = "н/д"
                    bar_color = "#8A96A8"
                else:
                    pct = min(max(float(raw_pct), 0), 100)
                    pct_label = f"{pct:.0f}%"
                    if pct >= 70:
                        bar_color = "#118847"
                    elif pct >= 35:
                        bar_color = "#FF7A45"
                    else:
                        bar_color = "#DC4A4A"
                full_name = str(gr["strategic_goal"])
                short_name = full_name[:45] + ("…" if len(full_name) > 45 else "")
                _pres_goal_rows.append({
                    "code": str(gr["goal_code"]),
                    "name": short_name,
                    "full_name": full_name,
                    "value": pct,
                    "value_text": pct_label,
                    "color": bar_color,
                })

        # ── Slide 5: risk semantics exactly as current Presentation mode
        risk_map = risk_assessed.groupby("auto_risk").size().to_dict()
        count_high = risk_map.get("Критичний ризик", 0) + risk_map.get("Високий ризик", 0)
        count_medium = risk_map.get("Середній ризик", 0)
        count_low = risk_map.get("Низький ризик", 0)
        _presentation_q1 = snapshot_quarter_num == 1
        _presentation_q4 = snapshot_quarter_num == 4
        _pres_risk_share_value = risk_share

        if _presentation_q4:
            _assessed_final = active[active["execution_score"].notna()].copy()
            _result_achieved = _assessed_final.get(
                "result_achieved", pd.Series(False, index=_assessed_final.index)
            ).fillna(False).astype(bool)
            count_low = int(_result_achieved.sum())
            count_high = int(len(_assessed_final) - count_low)
            count_medium = partly_count
            _pres_risk_section = "Підсумок року"
            _pres_risk_title = "Фактичні річні результати"
            _pres_risk_high_label = "🔴 Результат не досягнуто"
            _pres_risk_medium_label = "🟡 Частково виконано"
            _pres_risk_low_label = "🟢 Результат досягнуто"
            _pres_risk_share_label = "Не досягнуто"
            _pres_risk_share_value = (count_high / total_active * 100.0) if total_active else None
            _pres_fourth_label = "Результатів досягнуто"
            _pres_fourth_value = count_low / len(_assessed_final) * 100.0 if len(_assessed_final) else 0.0
        elif _presentation_q1:
            _q1_summary = dashboard_risk_v2.risk_summary(active)
            count_high = int(_q1_summary.get("preliminary_attention_count") or 0)
            count_medium = int(_q1_summary.get("preliminary_forecast_count") or 0)
            count_low = 0
            _pres_risk_section = "Попередні сигнали I кварталу"
            _pres_risk_title = "Попередній прогноз без стандартної категоризації ризику"
            _pres_risk_high_label = "Сигнали уваги"
            _pres_risk_medium_label = "Сформовано попередніх прогнозів"
            _pres_risk_low_label = "Стандартних категорій ризику"
            _pres_risk_share_label = "Попередніх сигналів уваги"
            _pres_risk_share_value = (count_high / total_active * 100.0) if total_active else None
            _pres_fourth_label = "Середнє попереднє досягнення"
            _pres_fourth_value = float(_q1_summary.get("preliminary_forecast_average") or 0.0)
        else:
            _pres_risk_section = "Автоматична оцінка ризиків"
            _pres_risk_title = "Розподіл ризиків недосягнення"
            _pres_risk_high_label = "🔴 Критичний / високий ризик"
            _pres_risk_medium_label = "🟡 Середній ризик"
            _pres_risk_low_label = "🟢 Низький ризик"
            _pres_risk_share_label = "Частка з ризиком"
            _pres_fourth_label = "Частка без суттєвого ризику"
            _pres_fourth_value = float(low_risk_share) if low_risk_share is not None else 0.0

        # ── Applied filter state for slide 1
        _year_text = ", ".join(str(y) for y in selected_years) if selected_years else "Усі роки"
        _quarter_text = ", ".join(selected_quarters) + " кв." if selected_quarters else "Усі квартали"
        _ssp_text = (
            f"ССП: {', '.join(selected_department_indices)}"
            if selected_department_indices else "Усі підрозділи"
        )
        _pres_filter_pills = [
            f"📅 {_year_text}",
            f"🗓 {_quarter_text}",
            f"🏢 {_ssp_text}",
            f"📌 {total_active} заходів у зрізі",
            f"🕐 {_presentation_generated_at.strftime('%d.%m.%Y %H:%M')}",
        ]
        _applied_filter_state = {
            "years": list(selected_years or []),
            "quarters": list(selected_quarters or []),
            "departments": list(selected_department_indices or []),
            "goals": list(selected_goals or []),
            "tasks": list(selected_tasks or []),
            "measures": list(selected_measures or []),
            "product_types": list(selected_product_types or []),
            "deputies": list(selected_deputies or []),
            "sources": list(selected_sources or []),
            "financing": list(selected_financing or []),
            "kpkvk": list(selected_kpkvk or []),
            "data_source_mode": data_source_mode,
        }

        # ── Slide 7: finance from the same existing Dashboard finance adapter
        pres_fin_year = _finance_selected_year(selected_years)
        pres_fin_measures = _prepare_dashboard_finance_measures(active, pres_fin_year)
        pres_fin_total = len(pres_fin_measures)
        pres_fin_db = len(_finance_group_rows(pres_fin_measures, "state"))
        pres_fin_mtd = len(_finance_group_rows(pres_fin_measures, "mtd"))
        pres_fin_other = len(_finance_group_rows(pres_fin_measures, "other"))
        pres_fin_no = len(_finance_group_rows(pres_fin_measures, "none"))
        pres_budget_rows = _finance_group_rows(pres_fin_measures, "budget")
        pres_budget_values = pd.to_numeric(
            pres_budget_rows.get("_finance_plan_bln", pd.Series(dtype=float)),
            errors="coerce",
        ).dropna()
        pres_budget_sum = float(pres_budget_values.sum()) if not pres_budget_values.empty else None
        pres_budget_str = (
            f"{_finance_amount_text(pres_budget_sum)} млрд грн"
            if pres_budget_sum is not None else "н/д"
        )
        _pres_fin_groups = []
        for _label, _cnt, _color in [
            ("Державний бюджет", pres_fin_db, "#005BBB"),
            ("МТД / кошти партнерів", pres_fin_mtd, "#00A8A8"),
            ("Небюджетні / інші", pres_fin_other, "#FF7A45"),
            ("Без фінансування", pres_fin_no, "#8A96A8"),
        ]:
            _pct_v = round(_cnt / pres_fin_total * 100, 1) if pres_fin_total else 0
            _pres_fin_groups.append({
                "label": _label,
                "count": int(_cnt),
                "percent": _pct_v,
                "display": f"{int(_cnt)} ({_pct_v}%)",
                "color": _color,
            })

        _pres_kpkvk_rows = []
        for _, row in dashboard_finance_v2.budget_program_ranking(pres_fin_measures, selected_kpkvk).head(6).iterrows():
            _pres_kpkvk_rows.append({
                "code": row["КПКВК"],
                "name": row["Бюджетна програма"],
                "count": int(row["Заходів"]),
                "count_text": f"{int(row['Заходів'])} заходів",
                "budget_text": f"{_finance_amount_text(row['План'])} млрд грн" if pd.notna(row["План"]) else "—",
            })

        # ── Slide 6: current V3 attention ranking, shaped once for both renderers
        _pres_top5_rows = []
        top5_data = active.loc[dashboard_risk_v2.attention_mask(active)].copy()
        _severity_rank = {
            "Критичний ризик": 4,
            "Високий ризик": 3,
            "Середній ризик": 2,
            "Низький ризик": 1,
        }
        top5_data["_attention_rank"] = top5_data.get(
            "risk_level", pd.Series(index=top5_data.index, dtype=object)
        ).map(_severity_rank).fillna(0)
        _final_missing = top5_data.get(
            "final_missing_result", pd.Series(False, index=top5_data.index)
        ).fillna(False).astype(bool)
        _forecast_kind = top5_data.get(
            "forecast_kind", pd.Series("", index=top5_data.index)
        ).fillna("")
        _result_achieved = top5_data.get(
            "result_achieved", pd.Series(False, index=top5_data.index)
        ).fillna(False).astype(bool)
        top5_data.loc[_final_missing, "_attention_rank"] = 5
        top5_data.loc[(_forecast_kind == "final") & ~_result_achieved, "_attention_rank"] = 5
        top5_data = top5_data.sort_values(
            ["_attention_rank", "execution_score"],
            ascending=[False, True],
            na_position="last",
        ).head(5)

        for _, tr in top5_data.iterrows():
            risk_label = str(tr.get("auto_risk", "") or "")
            risk_color = RISK_COLORS.get(risk_label, RISK_COLORS["Не оцінюється"])
            dep_short = str(tr.get("department", ""))[:12]
            full_name = str(tr.get("name", ""))
            name_short = full_name[:70] + ("…" if len(full_name) > 70 else "")
            _perf = pd.to_numeric(pd.Series([tr.get("performance_score")]), errors="coerce").iloc[0]
            if pd.isna(_perf):
                _perf = 0.0
            _pres_top5_rows.append({
                "risk_label": risk_label,
                "risk_color": risk_color,
                "name": name_short,
                "full_name": full_name,
                "code": str(tr.get("code", "") or ""),
                "department": dep_short,
                "status": str(tr.get("status_display", "") or ""),
                "performance": float(_perf),
                "performance_text": f"{float(_perf):.0f}%",
            })

        # Current Presentation mode historically printed the raw numeric bar value.
        # Capture that display string in the payload so HTML and PDF cannot diverge.
        def _pres_bar_display(value):
            return f"{value}%"

        _fourth_bar_value = round(_pres_fourth_value, 1)
        _presentation_payload = build_presentation_payload(
            generated_at=_presentation_generated_at,
            applied_filters=_applied_filter_state,
            title={
                "eyebrow": "🇺🇦 Міністерство економіки та довкілля України",
                "title": "Аналітичний дашборд результативності стратегічного плану",
                "subtitle": (
                    "Комплексна панель моніторингу та оцінювання стратегічних результатів — "
                    "в розрізі стратегічних цілей, завдань та самостійних структурних підрозділів."
                ),
                "filter_pills": _pres_filter_pills,
            },
            verdict={
                "section": "Висновок системи",
                "severity": verdict_class,
                "emoji": verdict_emoji,
                "title": conclusion_title,
                "text": conclusion_text,
                "cards": [
                    {
                        "label": "Виконання СП",
                        "value": completion,
                        "value_text": _format_percent(completion),
                        "subtitle": "Середнє по заходах у зрізі",
                        "color": "#FFFFFF",
                    },
                    {
                        "label": "Покриття",
                        "value": coverage,
                        "value_text": _format_percent(coverage),
                        "subtitle": "Заходів з поданими даними",
                        "color": "#FFFFFF",
                    },
                    {
                        "label": "Виконання за цілями",
                        "value": goal_execution,
                        "value_text": _format_percent(goal_execution),
                        "subtitle": "Ієрархічна оцінка через завдання",
                        "color": "#4D8DFF",
                    },
                ],
            },
            key_metrics={
                "section": "Ключові показники",
                "title": "Статистика виконання заходів",
                "subtitle": f"{period_label} · {total_active} заходів у зрізі",
                "cards": [
                    {"label": "Всього заходів", "value": total_active, "value_text": str(total_active), "sub_text": "100%", "kind": "blue", "color": "#4D8DFF"},
                    {"label": "Виконано", "value": completed_count, "value_text": str(completed_count), "sub_text": pct_value(completed_count, total_active), "kind": "green", "color": "#00A8A8"},
                    {"label": approval_metric_label, "value": approved_requests_count, "value_text": str(approved_requests_count), "sub_text": pct_value(approved_requests_count, total_active), "kind": "green", "color": "#00A8A8"},
                    {"label": "Частково виконано", "value": partly_count, "value_text": str(partly_count), "sub_text": pct_value(partly_count, total_active), "kind": "yellow", "color": "#F4B400"},
                    {"label": "Не подано", "value": not_counted_count, "value_text": str(not_counted_count), "sub_text": pct_value(not_counted_count, total_active), "kind": "red", "color": "#FF7A45"},
                    {"label": "Не виконано", "value": not_done_count, "value_text": str(not_done_count), "sub_text": pct_value(not_done_count, total_active), "kind": "red", "color": "#FF7A45"},
                    {"label": "Не настав час", "value": not_time_count, "value_text": str(not_time_count), "sub_text": pct_value(not_time_count, total_active), "kind": "gray", "color": "#8A96A8"},
                ],
                "bars": [
                    {"label": "Виконання за заходами", "value": completion or 0, "value_text": _pres_bar_display(completion or 0), "color": "#005BBB"},
                    {"label": "Виконання за цілями", "value": goal_execution or 0, "value_text": _pres_bar_display(goal_execution or 0), "color": "#4D8DFF"},
                    {"label": "Покриття моніторингом", "value": coverage or 0, "value_text": _pres_bar_display(coverage or 0), "color": "#00A8A8"},
                    {"label": _pres_fourth_label, "value": _fourth_bar_value, "value_text": _pres_bar_display(_fourth_bar_value), "color": "#118847"},
                ],
            },
            strategic_goals={
                "section": "Стратегічні цілі",
                "title": "Виконання за стратегічними цілями",
                "subtitle": f"Відсоток виконання по кожній стратегічній цілі · {period_label}",
                "rows": _pres_goal_rows,
                "empty_text": "Дані відсутні за обраними фільтрами",
            },
            risks={
                "section": _pres_risk_section,
                "title": _pres_risk_title,
                "subtitle": f"{total_active} заходів у зрізі · {period_label}",
                "cards": [
                    {"label": _pres_risk_high_label, "value": count_high, "value_text": str(count_high), "sub_text": f"{pct_value(count_high, total_active)} від усіх заходів", "kind": "high", "color": "#DC4A4A"},
                    {"label": _pres_risk_medium_label, "value": count_medium, "value_text": str(count_medium), "sub_text": f"{pct_value(count_medium, total_active)} від усіх заходів", "kind": "medium", "color": "#F4B400"},
                    {"label": _pres_risk_low_label, "value": count_low, "value_text": str(count_low), "sub_text": f"{pct_value(count_low, total_active)} від усіх заходів", "kind": "low", "color": "#1E9E57"},
                ],
                "summary_label": "Загальний висновок системи",
                "summary_text": conclusion_text,
                "tags": [
                    f"{_pres_risk_share_label}: {_format_percent(_pres_risk_share_value)}",
                    f"Без даних: {without_data} заходів",
                ],
                "mode": "q1" if _presentation_q1 else ("q4" if _presentation_q4 else "q2_q3"),
            },
            top5={
                "section": "Увага керівництва",
                "title": "Топ-5 проблемних заходів",
                "subtitle": (
                    "V3 attention signals: ризик, відсутність подання, final failure "
                    f"або конфлікт даних · {period_label}"
                ),
                "rows": _pres_top5_rows,
                "empty_text": "Критичних заходів не виявлено",
            },
            finance={
                "section": "Фінансування заходів",
                "title": "Структура та обсяги фінансування",
                "subtitle": f"{period_label} · {pres_fin_total} заходів у зрізі",
                "sources_label": "Джерела фінансування",
                "groups": _pres_fin_groups,
                "budget": {
                    "label": f"Бюджет ДБ {pres_fin_year}",
                    "value": pres_budget_sum,
                    "value_text": pres_budget_str,
                    "subtitle": "часткові дані — не всі заходи мають суми",
                },
                "kpkvk_label": "Топ КПКВК за кількістю заходів",
                "kpkvk_rows": _pres_kpkvk_rows,
                "kpkvk_empty_text": "КПКВК не визначено",
            },
        )
        _pres = presentation_slides_by_key(_presentation_payload)

        # ── PDF: renderer only, no duplicate calculations
        render_presentation_export(_presentation_payload, _presentation_generated_at)

        # ── HTML renderer from the exact same payload/CSS
        import streamlit.components.v1 as components
        components.html(
            build_presentation_html(_presentation_payload),
            height=600,
            scrolling=True,
        )
        return

    # ============================================================
    # СЕКЦІЯ: МОМЕНТНИЙ ЗРІЗ
    # ============================================================

    # Висновок, інсайти та панель показників моментного зрізу.
    if snapshot_context is not None and snapshot_monitoring_available:
        _activate_dashboard_context(snapshot_context)
        with snapshot_content:
            _render_section_summary(
                "Стан зараз",
                conclusion_text,
                badge=conclusion_title,
                metrics=[
                    f"Виконання за заходами: {_format_percent(completion)}",
                    f"Виконання за цілями: {_format_percent(goal_execution)}",
                    f"Покриття: {_format_percent(coverage)}",
                    f"Заходів у зрізі: {total_active}",
                ],
                tone=conclusion_badge,
            )

            @st.fragment
            def render_execution_detail(context):
                active = context["active"]
                total_active = context["total_active"]
                completed_count = context["completed_count"]
                approved_requests_count = context["approved_requests_count"]
                not_counted_count = context["not_counted_count"]
                not_done_count = context["not_done_count"]
                obsolete_count = context["obsolete_count"]
                not_time_count = context["not_time_count"]
                partly_count = context["partly_count"]
                approval_metric_label = context["approval_metric_label"]
                _main_kpi_items = [
                    {"key": "all", "title": "Заходів", "count": total_active, "percent": "100.0%", "color": "kpi-blue"},
                    {"key": "completed", "title": "Виконано", "count": completed_count, "percent": pct_value(completed_count, total_active), "color": "kpi-green"},
                    {"key": "approved", "title": approval_metric_label, "count": approved_requests_count, "percent": pct_value(approved_requests_count, total_active), "color": "kpi-green"},
                    {"key": "not_counted", "title": "Не подано", "count": not_counted_count, "percent": pct_value(not_counted_count, total_active), "color": "kpi-red"},
                    {"key": "not_done", "title": "Не виконано", "count": not_done_count, "percent": pct_value(not_done_count, total_active), "color": "kpi-red"},
                    {"key": "obsolete", "title": "Втратило актуальність", "count": obsolete_count, "percent": pct_value(obsolete_count, total_active), "color": "kpi-gray"},
                    {"key": "not_time", "title": "Не настав час", "count": not_time_count, "percent": pct_value(not_time_count, total_active), "color": "kpi-gray"},
                    {"key": "partly", "title": "Частково виконано", "count": partly_count, "percent": pct_value(partly_count, total_active), "color": "kpi-yellow"},
                ]
                _selected_kpi = render_kpi_grid(_main_kpi_items, interactive=True, query_key="kpi")

                if data_source_mode == operational.MODE_OPERATIONAL:
                    # Detail must match the KPI count: only a real current-quarter
                    # effective submission has passed the coordinator in this period.
                    current_submitted_mask = active.get(
                        "submitted_current_period",
                        active.get("submitted", pd.Series(False, index=active.index)),
                    ).fillna(False).astype(bool)
                    _approved_detail = active[current_submitted_mask].copy()
                else:
                    _approved_detail = active[
                        active.get("approval_status", pd.Series(index=active.index, dtype=str))
                        .astype(str).str.strip() == "Погоджено"
                    ].copy()

                _kpi_detail_frames = {
                    "all": active.copy(),
                    "completed": active[active["status_display"] == "Виконано"].copy(),
                    "approved": _approved_detail,
                    "not_counted": active[active["status"] == "Не подано"].copy(),
                    "not_done": active[
                        (active["status_display"] == "Не виконано") & (active["status"] != "Не подано")
                    ].copy(),
                    "obsolete": active[active["status_display"] == "Втратило актуальність"].copy(),
                    "not_time": active[active["status_display"] == "Не настав час"].copy(),
                    "partly": active[active["status_display"] == "Частково виконано"].copy(),
                }


                if _selected_kpi in _kpi_detail_frames:
                    _selected_item = next(item for item in _main_kpi_items if item["key"] == _selected_kpi)
                    _detail_frame = _kpi_detail_frames[_selected_kpi]
                    st.markdown(
                        '<div style="margin-top:16px;padding:16px 18px;background:#fff;border:1px solid #DCE4F0;'
                        'border-radius:14px;"><div style="font-size:17px;font-weight:900;color:#132238;">'
                        f'Dеталізація KPI: {_selected_item["title"]} '
                        '<span style="font-size:11px;color:#8A6400;background:#FDF3D8;border:1px solid #F4B400;'
                        'border-radius:999px;padding:3px 8px;">тест</span></div>'
                        f'<div style="font-size:13px;color:#61708A;margin-top:4px;">На картці: {_selected_item["count"]}; '
                        f'у деталізації: {len(_detail_frame)}. Повторне натискання згортає блок.</div></div>',
                        unsafe_allow_html=True,
                    )
                    if len(_detail_frame) != int(_selected_item["count"]):
                        st.error("Кількість рядків деталізації не збігається з показником KPI.")
                    render_measure_rows_with_card_links(
                        _detail_frame,
                        key_prefix=f"dashboard_kpi_{_selected_kpi}",
                    )

            render_execution_detail(snapshot_context)

            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">Автоматичні інсайти</div>', unsafe_allow_html=True)
            st.markdown('<div class="section-subtitle">Пріоритетні загрози річному плану, прогалини даних та аномалії динаміки</div>', unsafe_allow_html=True)

            insight_count = 0

            goal_threats = _high_risk_groups(
                active,
                ["goal_code", "strategic_goal"],
            )
            for _, row in goal_threats.head(3).iterrows():
                goal_code = escape(clean(row.get("goal_code", "")) or "Без коду")
                render_insight(
                    "🔴 " + _high_risk_insight_text(f"Ціль {goal_code}", row),
                    "danger",
                )
                insight_count += 1

            department_threats = _high_risk_groups(
                explode_departments(active, selected_department_indices),
                ["ssp_department"],
            )
            for _, row in department_threats.head(3).iterrows():
                department = escape(
                    clean(row.get("ssp_department", "")) or "Не визначено"
                )
                render_insight(
                    "🔴 " + _high_risk_insight_text(f"Підрозділ {department}", row),
                    "danger",
                )
                insight_count += 1

            missing_departments = _missing_data_by_department(active, selected_department_indices)
            for _, row in missing_departments.head(3).iterrows():
                department = escape(
                    clean(row.get("ssp_department", "")) or "Не визначено"
                )
                missing_count = int(row.get("Заходів_без_даних", 0) or 0)
                render_insight(
                    f"⚠️ Підрозділ {department} не подав дані по "
                    f"{missing_count} заходах.",
                    "warn",
                )
                insight_count += 1

            goal_drops = _goal_quarter_drop_signals(snapshot_pairs[0][0], snapshot_pairs[0][1])
            for _, row in goal_drops.head(3).iterrows():
                goal_code = escape(clean(row.get("goal_code", "")) or "Без коду")
                drop = _format_summary_number(row.get("Падіння_вп"))
                render_insight(
                    f"📉 Різке зниження: виконання цілі {goal_code} впало на "
                    f"{drop} в.п. проти попереднього кварталу.",
                    "warn",
                )
                insight_count += 1

            if insight_count == 0:
                render_insight(
                    "Критичних сигналів, що потребують негайної уваги, не виявлено.",
                    "info",
                )

            st.markdown("</div>", unsafe_allow_html=True)

            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">Показники виконання стратегічного плану</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="section-subtitle">Щоб зберегти окремий графік — наведіть на нього курсор '
                'і натисніть значок 📷 (Download as PNG) у верхньому куті графіка.</div>',
                unsafe_allow_html=True,
            )
            st.markdown(f'<div class="section-subtitle">{snapshot_label}</div>', unsafe_allow_html=True)

            ind_col1, ind_col2 = st.columns(2)
            with ind_col1:
                fig_gauge = gauge_chart(completion, "Виконання за заходами")
                render_plotly_chart(fig_gauge, use_container_width=True)
                st.caption("Наскільки виконаний весь обсяг заходів?")
            with ind_col2:
                fig_goal_gauge = gauge_chart(goal_execution, "Виконання за стратегічними цілями")
                render_plotly_chart(fig_goal_gauge, use_container_width=True)
                st.caption("Наскільки збалансовано реалізуються стратегічні пріоритети?")

            _latest_risk_summary = snapshot_context.get("period_results", {}).get(
                (int(snapshot_pairs[0][0]), quarter_to_roman(snapshot_pairs[0][1])), {}
            ).get("risk_summary", {})
            _summary_items = [
                {"key":"coverage", "title":"Покриття моніторингом", "count": _format_percent(coverage), "percent":"Активні заходи з необхідним поданням", "color":"kpi-blue"},
                {"key":"achieved", "title":"Результатів уже досягнуто", "count": _format_percent(_latest_risk_summary.get("share_results_achieved")), "percent":"Частка оцінених заходів", "color":"kpi-green"},
                {"key":"safe", "title":"Без суттєвого ризику", "count": _format_percent(low_risk_share), "percent":"Досягнуто + низький ризик", "color":"kpi-green"},
                {"key":"high", "title":"Високий + критичний ризик", "count": _format_percent(risk_share), "percent":"Станом на обраний квартал", "color":"kpi-red"},
            ]
            render_kpi_grid(_summary_items, interactive=False)

            st.markdown("</div>", unsafe_allow_html=True)

    # Статуси виконання моментного зрізу.
    if snapshot_context is not None and snapshot_monitoring_available:
        _activate_dashboard_context(snapshot_context)
        with snapshot_content:
            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">Структура статусів виконання</div>', unsafe_allow_html=True)
            st.markdown('<div class="section-subtitle">Розподіл заходів у зрізі за станом виконання</div>', unsafe_allow_html=True)
            fig_tl = px.pie(
                status_counts,
                names="status_display",
                values="Кількість",
                hole=0.52,
                color="status_display",
                color_discrete_map={
                    "Виконано": "#118847", "Частково виконано": "#F4B400",
                    "Не виконано": "#DC4A4A", "Не подано": "#B42318",
                    "Не настав час": "#8A96A8", "Втратило актуальність": "#5b21b6",
                    "Не визначено": "#61708A",
                },
                labels={
                    "status_display": "Статус виконання",
                    "Кількість": "Кількість заходів",
                },
            )
            fig_tl.update_traces(
                textfont_size=12,
                textposition="outside",
                texttemplate="%{label}: %{percent:.1%}",
                marker=dict(line=dict(color="#ffffff", width=2))
            )
            fig_tl.update_layout(uniformtext_minsize=10, uniformtext_mode="hide")
            fig_tl.update_layout(
                **CHART_LAYOUT,
                height=340,
                showlegend=True,
            )
            apply_safe_plotly_layout(fig_tl, has_legend=True)
            render_plotly_chart(fig_tl, use_container_width=True)
            st.markdown("</div>", unsafe_allow_html=True)


    # ============================================================
    # СЕКЦІЯ: ЗА РОЗРІЗОМ — СТРАТЕГІЧНІ ЦІЛІ ТА ОРГАНІЗАЦІЙНІ РОЗРІЗИ
    # ============================================================

    # Виконання за стратегічними цілями та завданнями — multi-period Average/Latest/Change.

    def _execution_heat_color(value):
        if value is None or pd.isna(value):
            return "#F7F9FC"
        score = max(0.0, min(100.0, float(value))) / 100.0
        # Continuous red -> amber -> green scale; no categorical risk thresholds.
        if score <= 0.5:
            t = score / 0.5
            start, end = (251, 229, 229), (253, 243, 216)
        else:
            t = (score - 0.5) / 0.5
            start, end = (253, 243, 216), (228, 245, 236)
        rgb = tuple(round(start[i] + (end[i] - start[i]) * t) for i in range(3))
        return "#%02X%02X%02X" % rgb


    def _render_goal_heatmap(payload):
        tasks = payload.get("tasks", [])
        groups = payload.get("groups", [])
        cells = payload.get("cells", {})
        if not tasks:
            st.info("У цьому періоді немає активних заходів для побудови матриці.")
            return
        head = '<th class="task-col">Завдання</th>' + ''.join(
            f'<th>{escape(str(group))}</th>' for group in groups
        )
        body_rows = []
        for task_code, task_label in tasks:
            row_cells = [f'<td class="task-col">{escape(task_label)}</td>']
            for group in groups:
                cell = cells.get((task_code, group), {})
                count = int(cell.get("measure_count", 0) or 0)
                execution = cell.get("execution")
                statuses = cell.get("statuses", {}) or {}
                if not count:
                    row_cells.append('<td title="Немає заходів"><div class="dashboard-test-cell-value">—</div><div class="dashboard-test-cell-count">немає заходів</div></td>')
                    continue
                value_text = "н/д" if execution is None or pd.isna(execution) else f"{float(execution):.1f}%"
                tooltip_parts = [f"Заходів: {count}", f"Виконання: {value_text}"]
                tooltip_parts.extend(f"{status}: {number}" for status, number in sorted(statuses.items()))
                tooltip = escape(" · ".join(tooltip_parts), quote=True)
                segments = []
                for status, number in statuses.items():
                    width = (float(number) / count * 100.0) if count else 0.0
                    segments.append(
                        f'<span style="width:{width:.4f}%;background:{dashboard_matrices_v1.status_color(status)}"></span>'
                    )
                row_cells.append(
                    f'<td style="background:{_execution_heat_color(execution)}" title="{tooltip}">'
                    f'<div class="dashboard-test-cell-value">{value_text}</div>'
                    f'<div class="dashboard-test-cell-count">{count} заходів</div>'
                    f'<div class="dashboard-test-statusbar">{"".join(segments)}</div></td>'
                )
            body_rows.append('<tr>' + ''.join(row_cells) + '</tr>')
        html = (
            '<div class="dashboard-test-heatmap-scroll"><table class="dashboard-test-heatmap">'
            f'<thead><tr>{head}</tr></thead><tbody>{"".join(body_rows)}</tbody></table></div>'
        )
        st.markdown(html, unsafe_allow_html=True)


    def _render_goal_achievement_matrices(snapshot_pairs_for_matrix):
        st.markdown('<div class="section-card">', unsafe_allow_html=True)
        st.markdown('<div class="section-title">Матриці досягнення цілі</div>', unsafe_allow_html=True)
        st.markdown(
            '<div class="section-subtitle">Той самий застосований рік і квартал «Стану виконання». '
            'Глобальний фільтр «Статус виконання» не звужує матриці: вони завжди показують '
            'повний статусний розподіл структурного портфеля. Налаштування нижче змінюють лише представлення.</div>',
            unsafe_allow_html=True,
        )
        control_a, control_b = st.columns(2)
        with control_a:
            matrix_view = st.radio(
                "Вид матриці", ["Мозаїчна", "Теплова"], horizontal=True,
                key="dashboard_test_matrix_view",
            )
        with control_b:
            grouping = st.radio(
                "Групування", [dashboard_matrices_v1.GROUP_DEPUTY, dashboard_matrices_v1.GROUP_SSP],
                horizontal=True, key="dashboard_test_matrix_grouping",
            )

        if not _portfolio_goal_sections:
            st.info("У структурному портфелі немає стратегічних цілей.")
            st.markdown('</div>', unsafe_allow_html=True)
            return

        goal_codes = [section["goal_code"] for section in _portfolio_goal_sections]
        st.session_state.setdefault("dashboard_test_expanded_goals", [])
        expanded_codes = set(st.session_state["dashboard_test_expanded_goals"]).intersection(goal_codes)

        def set_expanded_goals(codes):
            st.session_state["dashboard_test_expanded_goals"] = list(codes)

        def toggle_goal(code):
            expanded = set(st.session_state["dashboard_test_expanded_goals"])
            expanded.symmetric_difference_update({code})
            set_expanded_goals(value for value in goal_codes if value in expanded)

        expand_all_col, collapse_all_col, _ = st.columns([1.15, 1.15, 4.7])
        with expand_all_col:
            st.button("Розгорнути все", key="dashboard_test_expand_all_goals", use_container_width=True,
                      on_click=set_expanded_goals, args=(goal_codes,))
        with collapse_all_col:
            st.button("Згорнути все", key="dashboard_test_collapse_all_goals", use_container_width=True,
                      on_click=set_expanded_goals, args=([],))

        # True lazy rendering: do not build even the canonical matrix snapshot until
        # at least one goal is actually expanded.
        matrix_rows = None
        group_columns = None

        for goal in _portfolio_goal_sections:
            code = goal["goal_code"]
            name = goal["goal_name"]
            count = int(goal["measure_count"])
            share = float(goal["portfolio_share_pct"])
            title = f"{code} — {name}" if name else code
            c1, c2 = st.columns([5.2, 1.0])
            with c1:
                st.markdown(
                    f'<div class="dashboard-test-goal-card"><div class="dashboard-test-goal-title">{escape(title)}</div>'
                    f'<div class="dashboard-test-goal-meta">{count} заходів · {share:.1f}% структурного портфеля</div></div>',
                    unsafe_allow_html=True,
                )
            expanded = code in expanded_codes
            with c2:
                st.button(
                    "Згорнути" if expanded else "Розгорнути",
                    key=f"dashboard_test_goal_toggle_{code}", use_container_width=True,
                    on_click=toggle_goal, args=(code,),
                )
            if not expanded:
                continue

            if matrix_rows is None:
                matrix_snapshot = _build_matrix_snapshot(snapshot_pairs_for_matrix)
                matrix_rows = dashboard_matrices_v1.matrix_dataset(matrix_snapshot, grouping)
                group_columns = dashboard_matrices_v1.all_groups(_structural_portfolio, grouping)
                selected_groups = (
                    {f"ССП {index}" for index in selected_department_indices}
                    if grouping == dashboard_matrices_v1.GROUP_SSP else set(selected_deputies)
                )
                if selected_groups:
                    group_columns = [group for group in group_columns if group in selected_groups]
                    matrix_rows = matrix_rows[matrix_rows["group"].isin(selected_groups)]

            goal_rows = matrix_rows[matrix_rows["goal_code"].eq(code)].copy()
            if goal_rows.empty:
                st.info("У застосованому періоді для цієї цілі немає активних заходів.")
                continue

            if matrix_view == "Мозаїчна":
                mosaic = dashboard_matrices_v1.mosaic_frame(matrix_rows, code)
                if mosaic.empty:
                    st.info("Недостатньо даних для мозаїчної матриці.")
                else:
                    fig = px.treemap(
                        mosaic, path=["task", "group", "status"], values="measure_weight",
                        color="status",
                        color_discrete_map={status: dashboard_matrices_v1.status_color(status) for status in mosaic["status"].unique()},
                        labels={"task": "Завдання", "group": grouping, "status": "Статус", "measure_weight": "Вага заходів"},
                    )
                    fig.update_traces(
                        texttemplate="%{label}",
                        hovertemplate="%{label}<br>Вага заходів: %{value:.2~f}<extra></extra>",
                        marker=dict(line=dict(color="#FFFFFF", width=1.5)),
                    )
                    fig.update_layout(height=max(440, min(760, 360 + len(mosaic) * 7)), margin=dict(l=8, r=8, t=24, b=8))
                    render_plotly_chart(fig, use_container_width=True)
            else:
                payload = dashboard_matrices_v1.heatmap_payload(matrix_rows, code, group_columns or [])
                _render_goal_heatmap(payload)
        st.markdown('</div>', unsafe_allow_html=True)


    if not presentation_mode and active_analytic_mode == MODE_SNAPSHOT:
        with snapshot_content:
            _render_goal_achievement_matrices(snapshot_pairs)

    if breakdown_context is not None:
        _activate_dashboard_context(breakdown_context)
        with breakdown_content:
            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">Виконання за стратегічними цілями</div>', unsafe_allow_html=True)
            if goal_comparison.empty:
                render_no_chart_data()
            else:
                sorted_goals = goal_comparison.sort_values("goal_code", key=lambda codes: codes.map(code_sort_key))
                render_goal_comparison(sorted_goals, goal_name_map)
            st.markdown("</div>", unsafe_allow_html=True)

            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">Виконання завдань</div>', unsafe_allow_html=True)
            st.markdown('<div class="section-subtitle">Середнє, останнє значення та зміна за вибраний період</div>', unsafe_allow_html=True)
            tasks_cmp = task_comparison.copy()
            if tasks_cmp.empty:
                render_no_chart_data()
            else:
                tasks_cmp["_sort"] = tasks_cmp["task_code"].apply(code_sort_key)
                tasks_cmp = tasks_cmp.sort_values("_sort")
                tasks_cmp["label"] = tasks_cmp.apply(
                    lambda r: _task_chart_label(r.get("task_code", ""), r.get("task_name", ""), 58),
                    axis=1,
                )
                fig_tasks = go.Figure(go.Bar(
                    orientation="h", y=tasks_cmp["label"], x=tasks_cmp["average_execution"],
                    marker_color="#00A8A8",
                    customdata=list(zip(tasks_cmp["latest_execution"], tasks_cmp["change_execution"])),
                    hovertemplate=(
                        "Середнє: %{x:.1f}%<br>Останнє: %{customdata[0]:.1f}%<br>"
                        "Зміна: %{customdata[1]:+.1f} в.п.<extra></extra>"
                    ),
                ))
                fig_tasks.update_layout(**CHART_LAYOUT, height=max(320, len(tasks_cmp) * 32 + 80),
                                        xaxis=dict(range=[0,105], ticksuffix="%", showgrid=True, gridcolor="#F7F9FC"),
                                        yaxis=dict(title=None, autorange="reversed"), showlegend=False)
                render_plotly_chart(fig_tasks, use_container_width=True)
            st.markdown("</div>", unsafe_allow_html=True)

    # Рейтинги й виконання за ССП та заступниками Міністра.
    if breakdown_context is not None:
        _activate_dashboard_context(breakdown_context)
        with breakdown_content:
            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">Рейтинг самостійних структурних підрозділів</div>', unsafe_allow_html=True)
            st.markdown(
                '<div class="section-subtitle"><b>Результативність ССП</b> — наскільки виконаний портфель заходів, за які цей ССП є головним виконавцем?<br>'
                '<b>Вага ССП у портфелі</b> — яку частину аналізованого портфеля становлять заходи цього ССП?<br>'
                '<b>Вплив на загальне недовиконання</b> — яку частину загального відставання формує цей ССП з урахуванням масштабу його портфеля?</div>',
                unsafe_allow_html=True,
            )
            ssp_cmp = ssp_comparison.copy()
            if ssp_cmp.empty:
                render_no_chart_data()
            else:
                ssp_cmp = ssp_cmp.sort_values("average", ascending=False, na_position="last").reset_index(drop=True)
                ssp_cmp["Місце"] = range(1, len(ssp_cmp)+1)
                rank_display = ssp_cmp.rename(columns={
                    "ssp": "Самостійний структурний підрозділ", "average": "Середнє виконання, %",
                    "latest": "Останнє виконання, %", "change": "Зміна, в.п.",
                    "average_coverage": "Середнє покриття, %", "latest_coverage": "Останнє покриття, %",
                    "risk_high_critical_latest": "Високий + критичний ризик, %",
                    "portfolio_weight_pct": "Вага портфеля, %",
                    "underperformance_contribution_pct": "Частка у загальному недовиконанні, %",
                    "risk_contribution_pct": "Частка у загальній концентрації ризику, %",
                })
                _ssp_display_numeric_columns = [
                    "Середнє виконання, %", "Останнє виконання, %", "Зміна, в.п.",
                    "Середнє покриття, %", "Останнє покриття, %",
                    "Високий + критичний ризик, %", "Вага портфеля, %",
                    "Частка у загальному недовиконанні, %",
                    "Частка у загальній концентрації ризику, %",
                ]
                render_dashboard_table(
                    rank_display[["Місце", "Самостійний структурний підрозділ", "Середнє виконання, %",
                                  "Останнє виконання, %", "Зміна, в.п.", "Середнє покриття, %",
                                  "Останнє покриття, %", "Високий + критичний ризик, %",
                                  "Вага портфеля, %", "Частка у загальному недовиконанні, %",
                                  "Частка у загальній концентрації ризику, %"]],
                    hide_index=True,
                    formatters={
                        column: (lambda value: _format_table_number(value, 2))
                        for column in _ssp_display_numeric_columns
                    },
                    variant="ranking",
                    focus_column="Останнє виконання, %",
                    metric_columns={
                        "Середнє виконання, %": "blue", "Останнє виконання, %": "blue",
                        "Середнє покриття, %": "blue", "Останнє покриття, %": "blue",
                        "Високий + критичний ризик, %": "red",
                    },
                    delta_columns={"Зміна, в.п."},
                    risk_columns={"Високий + критичний ризик, %"},
                    column_groups={
                        "Ідентифікація": {"columns": ["Місце", "Самостійний структурний підрозділ"], "color": "navy"},
                        "Виконання": {"columns": ["Середнє виконання, %", "Останнє виконання, %", "Зміна, в.п."], "color": "blue"},
                        "Покриття": {"columns": ["Середнє покриття, %", "Останнє покриття, %"], "color": "light-blue"},
                        "Ризик": {"columns": ["Високий + критичний ризик, %"], "color": "red"},
                        "Портфель": {"columns": ["Вага портфеля, %", "Частка у загальному недовиконанні, %", "Частка у загальній концентрації ризику, %"], "color": "navy"},
                    },
                    column_widths={"Самостійний структурний підрозділ": 92},
                    header_alignment="center",
                    column_alignments={
                        column: "center"
                        for column in [
                            "Місце", "Самостійний структурний підрозділ",
                            "Середнє виконання, %", "Останнє виконання, %",
                            "Зміна, в.п.", "Середнє покриття, %",
                            "Останнє покриття, %", "Високий + критичний ризик, %",
                            "Вага портфеля, %",
                            "Частка у загальному недовиконанні, %",
                            "Частка у загальній концентрації ризику, %",
                        ]
                    },
                    row_class_fn=_signal_delta_row_class,
                    signal_edges=True,
                )
                st.caption(
                    "Ризик у рейтингу — станом на останній вибраний звітний квартал; між кварталами він не усереднюється. "
                    "Вага та внески розраховані для базового портфеля до застосування ССП-фільтра."
                )

                ssp_plot = ssp_cmp.copy(); ssp_plot["ssp"] = ssp_plot["ssp"].astype(str)
                fig_ssp = go.Figure()
                _ssp_hover = pd.DataFrame({
                    "change": ssp_plot["change"].map(
                        lambda value: "—" if pd.isna(value) else f"{float(value):+.1f} в.п."
                    ),
                    "weight": ssp_plot["portfolio_weight_pct"].map(
                        lambda value: "—" if pd.isna(value) else f"{float(value):.1f}%"
                    ),
                    "underperformance": ssp_plot["underperformance_contribution_pct"].map(
                        lambda value: "—" if pd.isna(value) else f"{float(value):.1f}%"
                    ),
                }).to_numpy()
                fig_ssp.add_trace(go.Bar(x=ssp_plot["ssp"], y=ssp_plot["average"], name="Середнє", marker_color="#005BBB",
                                         customdata=_ssp_hover,
                                         hovertemplate=(
                                             "Середнє: %{y:.1f}%<br>Зміна: %{customdata[0]}<br>"
                                             "Вага портфеля: %{customdata[1]}<br>"
                                             "Частка у загальному недовиконанні: %{customdata[2]}<extra></extra>"
                                         )))
                fig_ssp.add_trace(go.Scatter(x=ssp_plot["ssp"], y=ssp_plot["latest"], name="Останнє",
                                             mode="markers", marker=dict(size=10, symbol="diamond", color="#F4B400"),
                                             hovertemplate="Останнє: %{y:.1f}%<extra></extra>"))
                fig_ssp.update_layout(**CHART_LAYOUT, height=390, xaxis=dict(tickangle=-35),
                                      yaxis=dict(range=[0,105], ticksuffix="%", showgrid=True, gridcolor="#F7F9FC"))
                apply_safe_plotly_layout(fig_ssp, has_legend=True)
                render_plotly_chart(fig_ssp, use_container_width=True)
            st.markdown("</div>", unsafe_allow_html=True)

            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">Виконання за Заступниками Міністра</div>', unsafe_allow_html=True)
            dep_cmp = deputy_comparison.copy()
            if dep_cmp.empty:
                render_no_chart_data()
            else:
                dep_display = dep_cmp.rename(columns={
                    "deputy":"Заступник Міністра", "average":"Середнє виконання, %", "latest":"Останнє виконання, %",
                    "change":"Зміна, в.п.", "average_coverage":"Середнє покриття, %", "latest_coverage":"Останнє покриття, %",
                    "risk_high_critical_latest":"Високий + критичний ризик, %",
                })
                _deputy_display_numeric_columns = [
                    "Середнє виконання, %", "Останнє виконання, %", "Зміна, в.п.",
                    "Середнє покриття, %", "Останнє покриття, %",
                    "Високий + критичний ризик, %",
                ]
                render_dashboard_table(
                    dep_display[["Заступник Міністра","Середнє виконання, %","Останнє виконання, %",
                                 "Зміна, в.п.","Середнє покриття, %","Останнє покриття, %",
                                 "Високий + критичний ризик, %"]],
                    hide_index=True,
                    formatters={
                        column: (lambda value: _format_table_number(value, 2))
                        for column in _deputy_display_numeric_columns
                    },
                    variant="ranking",
                    focus_column="Останнє виконання, %",
                    metric_columns={
                        "Середнє виконання, %": "blue", "Останнє виконання, %": "blue",
                        "Середнє покриття, %": "blue", "Останнє покриття, %": "blue",
                        "Високий + критичний ризик, %": "red",
                    },
                    delta_columns={"Зміна, в.п."},
                    risk_columns={"Високий + критичний ризик, %"},
                    column_groups={
                        "Ідентифікація": {"columns": ["Заступник Міністра"], "color": "navy"},
                        "Виконання": {"columns": ["Середнє виконання, %", "Останнє виконання, %", "Зміна, в.п."], "color": "blue"},
                        "Покриття": {"columns": ["Середнє покриття, %", "Останнє покриття, %"], "color": "light-blue"},
                        "Ризик": {"columns": ["Високий + критичний ризик, %"], "color": "red"},
                    },
                    table_width="100%",
                    column_widths={
                        "Заступник Міністра": "24%",
                        "Середнє виконання, %": "13%",
                        "Останнє виконання, %": "13%",
                        "Зміна, в.п.": "10%",
                        "Середнє покриття, %": "14%",
                        "Останнє покриття, %": "14%",
                        "Високий + критичний ризик, %": "12%",
                    },
                    header_alignment="center",
                    column_alignments={
                        "Заступник Міністра": "left",
                        "Середнє виконання, %": "center",
                        "Останнє виконання, %": "center",
                        "Зміна, в.п.": "center",
                        "Середнє покриття, %": "center",
                        "Останнє покриття, %": "center",
                        "Високий + критичний ризик, %": "center",
                    },
                    row_class_fn=_signal_delta_row_class,
                    signal_edges=True,
                )
                dep_plot = dep_cmp.copy(); dep_plot["short"] = dep_plot["deputy"].astype(str).str[:32]
                fig_deputy = go.Figure()
                fig_deputy.add_trace(go.Bar(x=dep_plot["short"], y=dep_plot["average"], name="Середнє", marker_color="#00A8A8",
                                            customdata=dep_plot["change"], hovertemplate="Середнє: %{y:.1f}%<br>Зміна: %{customdata:+.1f} в.п.<extra></extra>"))
                fig_deputy.add_trace(go.Scatter(x=dep_plot["short"], y=dep_plot["latest"], name="Останнє", mode="markers",
                                                marker=dict(size=10, symbol="diamond", color="#F4B400")))
                fig_deputy.update_layout(**CHART_LAYOUT, height=445, xaxis=dict(tickangle=-30, automargin=True),
                                         yaxis=dict(range=[0,105], ticksuffix="%", showgrid=True, gridcolor="#F7F9FC"))
                apply_safe_plotly_layout(fig_deputy, has_legend=True)
                # This chart has long rotated names; move only its legend lower than
                # the generic safe-layout default and reserve enough bottom space.
                fig_deputy.update_layout(
                    height=445,
                    margin=dict(l=10, r=10, t=40, b=170),
                    legend=dict(
                        orientation="h", x=0.5, xanchor="center",
                        y=-0.52, yanchor="top", bgcolor="rgba(0,0,0,0)",
                    ),
                )
                render_plotly_chart(fig_deputy, use_container_width=True)
                st.caption("Ризик — станом на останній вибраний квартал.")
            st.markdown("</div>", unsafe_allow_html=True)

    # ============================================================
    # РИЗИКИ: КРУГОВА І МАТРИЦЯ — МОМЕНТНИЙ ЗРІЗ; СТРУКТУРА — ЗА РОЗРІЗОМ
    # ============================================================

    # Кругова автоматична оцінка ризиків.
    if snapshot_context is not None and snapshot_monitoring_available:
        _activate_dashboard_context(snapshot_context)
        with snapshot_content:
            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            if quarter_to_roman(snapshot_pairs[0][1]) == "IV":
                st.markdown('<div class="section-title">Підсумок року</div>', unsafe_allow_html=True)
                st.info("У IV кварталі прогнозний ризик не розраховується. Оцінка базується на фактичному річному результаті.")
            else:
                st.markdown('<div class="section-title">Автоматична оцінка ризиків</div>', unsafe_allow_html=True)
                if quarter_to_roman(snapshot_pairs[0][1]) == "I":
                    _q1_risk_summary = dashboard_risk_v2.risk_summary(active)
                    st.info(
                        "I квартал — попередній прогноз. Стандартні категорії низького / середнього / високого / критичного ризику "
                        "не застосовуються до появи другого квартального спостереження. "
                        f"Сформовано прогнозів: {int(_q1_risk_summary.get('preliminary_forecast_count') or 0)}; "
                        f"сигналів уваги: {int(_q1_risk_summary.get('preliminary_attention_count') or 0)}."
                    )
                elif risk_counts.empty:
                    st.info("Недостатньо даних для прогнозної оцінки ризику.")
                else:
                    fig_risk_pie = px.pie(
                        risk_counts, names="auto_risk", values="Кількість", hole=0.52,
                        color="auto_risk", color_discrete_map=RISK_COLORS,
                        category_orders={"auto_risk": RISK_ORDER},
                        labels={"auto_risk":"Рівень ризику","Кількість":"Кількість заходів"},
                    )
                    fig_risk_pie.update_traces(textfont_size=12, marker=dict(line=dict(color="#ffffff", width=2)))
                    fig_risk_pie.update_layout(**CHART_LAYOUT, height=320, showlegend=True)
                    apply_safe_plotly_layout(fig_risk_pie, has_legend=True)
                    render_plotly_chart(fig_risk_pie, use_container_width=True)
            st.markdown("</div>", unsafe_allow_html=True)

    # Структура ризиків за ССП.
    if breakdown_context is not None:
        _activate_dashboard_context(breakdown_context)
        with breakdown_content:
            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title" style="margin-top:0;">Структура ризиків за самостійними структурними підрозділами</div>', unsafe_allow_html=True)
            st.caption("Спільний захід враховано у кожного головного виконавця. Ризик у підсумку плану рахують один раз за заходом.")
            stacked = dep_active.groupby(["ssp_department", "auto_risk"]).size().reset_index(name="Кількість") if not dep_active.empty else pd.DataFrame()
            stacked_vis = stacked[stacked["auto_risk"] != "Не оцінюється"].copy() if not stacked.empty else pd.DataFrame()
            if stacked_vis.empty:
                st.info("Для останнього вибраного кварталу прогнозний ризик не оцінюється або недостатньо даних.")
            else:
                stacked_vis["_ssp_sort"] = stacked_vis["ssp_department"].apply(ssp_sort_value)
                stacked_vis = stacked_vis.sort_values("_ssp_sort")
                fig_risk_bar = px.bar(
                    stacked_vis, x="ssp_department", y="Кількість", color="auto_risk",
                    color_discrete_map=RISK_COLORS, barmode="stack",
                    category_orders={"auto_risk": RISK_ORDER},
                    labels={"ssp_department":"Самостійний структурний підрозділ","auto_risk":"Ризик","Кількість":"Кількість заходів"},
                )
                fig_risk_bar.update_layout(**CHART_LAYOUT, height=310,
                                           xaxis=dict(tickangle=-35,tickfont=dict(size=9),showgrid=False,
                                                      categoryorder="array",categoryarray=stacked_vis["ssp_department"].drop_duplicates().tolist()),
                                           yaxis=dict(showgrid=True,gridcolor="#F7F9FC"))
                apply_safe_plotly_layout(fig_risk_bar, has_legend=True)
                render_plotly_chart(fig_risk_bar, use_container_width=True)
            st.markdown("</div>", unsafe_allow_html=True)

    # Матриця виконання × прогнозоване досягнення річного плану.
    if snapshot_context is not None and snapshot_monitoring_available:
        _activate_dashboard_context(snapshot_context)
        with snapshot_content:
            st.markdown("<hr class='vis-separator'>", unsafe_allow_html=True)
            st.markdown('<div class="section-title" style="margin-top:0;">Матриця виконання × прогноз</div>', unsafe_allow_html=True)
            _matrix_preliminary = quarter_to_roman(snapshot_pairs[0][1]) == "I"
            _matrix_color_text = (
                "У I кварталі всі точки мають нейтральне попереднє оформлення; "
                if _matrix_preliminary else "Колір — рівень ризику; "
            )
            st.markdown(
                '<div class="section-subtitle">X — виконання річного плану; Y — прогнозоване досягнення річного плану. '
                + _matrix_color_text
                + 'розмір — кількість заходів. Горизонтальна лінія Y=100% позначає прогнозоване досягнення плану.</div>',
                unsafe_allow_html=True,
            )
            matrix_df = execution_forecast_matrix.copy()
            matrix_diag = execution_forecast_diagnostics or {}
            _matrix_quarter = quarter_to_roman(snapshot_pairs[0][1])
            _numeric_current = int(matrix_diag.get("numeric_current_count") or 0)
            _numeric_previous = int(matrix_diag.get("numeric_with_previous_fact_count") or 0)
            _numeric_forecast = int(matrix_diag.get("numeric_forecast_count") or 0)
            if _matrix_quarter == "IV":
                st.info("IV квартал — підсумок року. Прогнозна матриця більше не застосовується.")
            elif matrix_df.empty:
                if _numeric_current == 0:
                    st.info(
                        "У вибраному зрізі немає заходів із числовими річним планом і фактом; "
                        "матриця застосовується лише до кількісних показників."
                    )
                elif _matrix_quarter in {"II", "III"} and _numeric_previous == 0:
                    st.info(
                        f"У зрізі є {_numeric_current} заходів із числовим фактом і річним планом, "
                        "але для них не сформовано прогноз через відсутність валідного факту "
                        "попереднього кварталу."
                    )
                elif _numeric_forecast == 0:
                    st.info(
                        f"У зрізі є {_numeric_current} числових заходів, але жоден ще не має "
                        "повного набору спостережень, потрібного для прогнозу."
                    )
                else:
                    st.info(
                        f"Числовий прогноз сформовано для {_numeric_forecast} заходів, але після "
                        "поточного групування немає валідних точок для матриці."
                    )
            else:
                _matrix_risk_colors = dict(RISK_COLORS)
                _matrix_risk_colors["Попередній прогноз"] = RISK_COLORS["Не оцінюється"]
                fig_matrix = px.scatter(
                    matrix_df,
                    x="execution", y="forecast_attainment", size="group_size", color="risk_level",
                    text="group",
                    color_discrete_map=_matrix_risk_colors,
                    category_orders={
                        "risk_level": RISK_ORDER + ["Не оцінюється", "Попередній прогноз"]
                    },
                    labels={"execution":"Виконання річного плану, %",
                            "forecast_attainment":"Прогнозоване досягнення річного плану, %",
                            "risk_level":"Оцінка", "group_size":"Заходів", "group":"ССП"},
                    hover_data={"execution": ":.1f", "forecast_attainment": ":.1f", "group_size":True, "preliminary":True},
                )
                fig_matrix.add_hline(y=100, line_dash="dash", line_color="#61708A", annotation_text="Річний план 100%")
                fig_matrix.update_traces(textposition="top center")
                fig_matrix.update_layout(**CHART_LAYOUT, height=540,
                                         xaxis=dict(range=[0,105], ticksuffix="%", showgrid=True, gridcolor="#F7F9FC"),
                                         yaxis=dict(ticksuffix="%", showgrid=True, gridcolor="#F7F9FC"))
                apply_safe_plotly_layout(fig_matrix, has_legend=True)
                render_plotly_chart(fig_matrix, use_container_width=True)
                st.caption(
                    f"Матриця побудована за {_numeric_forecast} заходами з числовим прогнозом "
                    f"із {_numeric_current} числових заходів у зрізі."
                )
                if _matrix_quarter == "I":
                    st.caption("Попередній прогноз: сформовано лише за одним квартальним спостереженням. Стандартні категорії ризику в I кварталі не застосовуються.")



    # ============================================================
    # СЕКЦІЯ: ДИНАМІКА
    # ============================================================

    # Лінія динаміки з тих самих shared quarter snapshots.
    if not presentation_mode and dynamics_context is not None:
        _activate_dashboard_context(dynamics_context)
        with dynamics_content:
            trend_long = dynamics_shared.copy()
            _render_section_summary(
                "Куди рухаємось",
                "Динаміка побудована з тих самих квартальних snapshot, що й поточні KPI; квартали без моніторингу залишаються пропусками.",
                tone="neutral",
            )
            st.markdown('<div class="section-title">Динаміка виконання</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="section-subtitle">{dynamics_label}</div>', unsafe_allow_html=True)
            if trend_long.empty:
                render_no_chart_data()
            else:
                fig_trend = px.line(
                    trend_long, x="period", y="value", color="series", markers=True,
                    color_discrete_map={
                        "Виконання за заходами":"#005BBB",
                        "Виконання за стратегічними цілями":"#4D8DFF",
                        "Покриття":"#00A8A8",
                    },
                    labels={"period":"Період","value":"Значення, %","series":"Показник"},
                )
                fig_trend.update_traces(line_width=2.5, marker_size=7, connectgaps=False)
                fig_trend.update_layout(**CHART_LAYOUT, height=360,
                                        xaxis=dict(showgrid=False, tickangle=-20),
                                        yaxis=dict(showgrid=True, gridcolor="#F7F9FC", ticksuffix="%"),
                                        legend_title_text="Показник")
                apply_safe_plotly_layout(fig_trend, has_legend=True)
                render_plotly_chart(fig_trend, use_container_width=True)

            st.markdown("<hr class='vis-separator'>", unsafe_allow_html=True)
            st.markdown('<div class="section-title" style="margin-top:0;">Зміна виконання стратегічних цілей</div>', unsafe_allow_html=True)
            _goal_change_start = dynamics_pairs[0] if dynamics_pairs else None
            _goal_change_end = dynamics_pairs[-1] if dynamics_pairs else None
            _goal_change_range = (
                f"{_period_option_label(_goal_change_start)} → {_period_option_label(_goal_change_end)}"
                if _goal_change_start and _goal_change_end else "обраний період"
            )
            st.markdown(
                '<div class="section-subtitle">Показано зміну виконання стратегічної цілі за методикою «за завданнями»: '
                'останній квартал з оцінкою мінус перший квартал з оцінкою в обраному періоді. '
                'Додатне значення = покращення; від’ємне = погіршення. '
                f'Період: {_goal_change_range}.</div>',
                unsafe_allow_html=True,
            )
            goals_change = goal_comparison.copy()
            if goals_change.empty or not goals_change["change_by_tasks"].notna().any():
                render_no_chart_data()
            else:
                goals_change = goals_change[goals_change["change_by_tasks"].notna()].copy()
                goals_change["_sort"] = goals_change["goal_code"].apply(code_sort_key)
                goals_change = goals_change.sort_values("_sort", kind="stable")
                goals_change["label"] = goals_change.apply(
                    lambda row: _goal_change_label(
                        row["goal_code"], goal_name_map.get(row["goal_code"], row["goal_name"]), 62
                    ),
                    axis=1,
                )
                goals_change["start_by_tasks"] = (
                    pd.to_numeric(goals_change["latest_by_tasks"], errors="coerce")
                    - pd.to_numeric(goals_change["change_by_tasks"], errors="coerce")
                )
                goals_change["goal_hover_label"] = goals_change.apply(
                    lambda row: goal_name_map.get(row["goal_code"], row["goal_name"]),
                    axis=1,
                )
                fig_change = px.bar(
                    goals_change, x="change_by_tasks", y="label", orientation="h",
                    color="change_by_tasks", color_continuous_scale=["#DC4A4A","#F7F9FC","#118847"],
                    color_continuous_midpoint=0,
                    text=goals_change["change_by_tasks"].apply(lambda v: f"{v:+.1f} в.п."),
                    labels={"change_by_tasks":"Зміна, в.п.","label":"Стратегічна ціль"},
                )
                fig_change.update_traces(
                    customdata=goals_change[[
                        "goal_hover_label", "start_by_tasks", "latest_by_tasks", "change_by_tasks",
                        "first_period_by_tasks", "latest_period_by_tasks",
                    ]].to_numpy(),
                    hovertemplate=(
                        "<b>%{customdata[0]}</b><br>"
                        "%{customdata[4]}: %{customdata[1]:.1f}%<br>"
                        "%{customdata[5]}: %{customdata[2]:.1f}%<br>"
                        "Зміна: %{customdata[3]:+.1f} в.п.<extra></extra>"
                    ),
                )
                fig_change.update_layout(
                    **CHART_LAYOUT,
                    coloraxis_showscale=False,
                    xaxis=dict(zeroline=True, zerolinecolor="#61708A"),
                    yaxis=dict(title=None, automargin=True, autorange="reversed"),
                    height=max(300, len(goals_change) * 44 + 90),
                    margin=dict(l=280, r=25, t=40, b=50),
                )
                render_plotly_chart(fig_change, use_container_width=True)


    # Heatmap ССП × квартал — shared snapshots; valid 0% remains 0.
    if dynamics_context is not None:
        _activate_dashboard_context(dynamics_context)
        with dynamics_content:
            st.markdown('<div class="section-title">Heatmap: самостійний структурний підрозділ × квартал</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="section-subtitle">{dynamics_label}</div>', unsafe_allow_html=True)
            heat_rows = []
            for (year, quarter), item in period_results.items():
                snap = item.get("snapshot", pd.DataFrame())
                if snap.empty or not bool(snap.get("monitoring_conducted", pd.Series([True])).iloc[0]):
                    continue
                expanded = dashboard_filters_v2.expand_ssp_rows(snap, selected_department_indices or None)
                if expanded.empty:
                    continue
                for ssp, group in expanded.groupby("ssp"):
                    values = pd.to_numeric(group["execution_score"], errors="coerce").dropna()
                    if values.empty:
                        continue
                    heat_rows.append({
                        "Самостійний структурний підрозділ": str(ssp),
                        "Період": f"{year} {quarter}",
                        "Виконання": float(values.mean()),
                    })
            heat_df = pd.DataFrame(heat_rows)
            if heat_df.empty:
                render_no_chart_data()
            else:
                pivot = heat_df.pivot_table(
                    index="Самостійний структурний підрозділ", columns="Період",
                    values="Виконання", aggfunc="mean"
                )
                pivot = pivot.loc[sorted(pivot.index, key=ssp_sort_value)]
                fig_heat = px.imshow(
                    pivot, color_continuous_scale=["#FBE5E5", "#FDF3D8", "#E4F5EC"],
                    zmin=0, zmax=100, aspect="auto", text_auto=".0f",
                    labels=dict(x="Період", y="Підрозділ", color="Виконання, %"),
                )
                fig_heat.update_layout(**CHART_LAYOUT, height=max(300, len(pivot)*22+80),
                                       coloraxis_colorbar=dict(title="Викон., %", ticksuffix="%"),
                                       xaxis=dict(side="top", tickfont=dict(size=10)),
                                       yaxis=dict(tickfont=dict(size=9)), margin=dict(l=10,r=60,t=60,b=10))
                render_plotly_chart(fig_heat, use_container_width=True)

    # Таймлайн дедлайнів.
    if dynamics_context is not None:
        _activate_dashboard_context(dynamics_context)
        with dynamics_content:
            st.markdown('<div class="section-title">Таймлайн дедлайнів</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="section-subtitle">{snapshot_label} · Кількість заходів із дедлайном у кожному кварталі · розбивка за статусом виконання</div>',
                unsafe_allow_html=True,
            )

            # Стан кожного заходу беремо саме у кварталі його дедлайну, а не
            # лише з останнього snapshot. Так multi-period фільтр не губить III/IV.
            timeline_data = active_period_rows.copy()
            if "period_number" not in timeline_data.columns:
                timeline_data["period_number"] = timeline_data.apply(
                    lambda row: core_period_number(
                        row.get("period_year"), row.get("period_quarter")
                    ),
                    axis=1,
                )
            timeline_data["end_num"] = timeline_data["end_period"].apply(parse_period)
            timeline_data["period_number"] = pd.to_numeric(
                timeline_data["period_number"], errors="coerce"
            )
            timeline_data["end_num"] = pd.to_numeric(
                timeline_data["end_num"], errors="coerce"
            )

            q_num_map = {"I": 1, "II": 2, "III": 3, "IV": 4}
            selected_deadline_periods = [
                int(year) * 10 + q_num_map[quarter]
                for year, quarter in dynamics_pairs
                if quarter in q_num_map
            ]

            def end_num_to_label(n):
                y = int(n) // 10
                q_map = {1: "I", 2: "II", 3: "III", 4: "IV"}
                q = q_map.get(int(n) % 10, "?")
                return f"{y} {q}"

            deadline_order = [
                end_num_to_label(period) for period in selected_deadline_periods
            ]

            timeline_data = timeline_data[
                timeline_data["end_num"].isin(selected_deadline_periods)
                & (timeline_data["period_number"] == timeline_data["end_num"])
            ].copy()

            if selected_deadline_periods:
                def _tl_status(row):
                    status = clean(row.get("status_display", ""))
                    return (
                        status if status in core_statuses.MODEL_STATUSES
                        else core_statuses.ST_NOTDONE
                    )

                if not timeline_data.empty:
                    sort_cols = [
                        column for column in
                        ["code", "end_num", "request_submitted_at", "request_id"]
                        if column in timeline_data.columns
                    ]
                    if sort_cols:
                        timeline_data = timeline_data.sort_values(sort_cols)
                    timeline_data = timeline_data.drop_duplicates(
                        subset=["code", "end_num"], keep="last"
                    )
                    timeline_data["deadline_label"] = timeline_data["end_num"].apply(
                        end_num_to_label
                    )
                    timeline_data["tl_status"] = timeline_data.apply(_tl_status, axis=1)
                    tl_grouped = (
                        timeline_data
                        .groupby(["deadline_label", "tl_status"])
                        .size()
                        .reset_index(name="Кількість")
                    )
                else:
                    tl_grouped = pd.DataFrame(
                        columns=["deadline_label", "tl_status", "Кількість"]
                    )

                tl_status_order = list(core_statuses.MODEL_STATUSES)
                full_index = pd.MultiIndex.from_product(
                    [deadline_order, tl_status_order],
                    names=["deadline_label", "tl_status"],
                )
                tl_grouped = (
                    tl_grouped
                    .set_index(["deadline_label", "tl_status"])
                    .reindex(full_index, fill_value=0)
                    .reset_index()
                )

                tl_color_map = {
                    "Виконано": "#118847",
                    "Частково виконано": "#FF7A45",
                    "Не виконано": "#DC4A4A",
                    "Не настав час": "#8A96A8",
                    "Втратило актуальність": "#8A96A8",
                }

                fig_tl2 = px.bar(
                    tl_grouped,
                    x="deadline_label",
                    y="Кількість",
                    color="tl_status",
                    category_orders={
                        "deadline_label": deadline_order,
                        "tl_status": tl_status_order,
                    },
                    color_discrete_map=tl_color_map,
                    barmode="stack",
                    labels={
                        "deadline_label": "Квартал дедлайну",
                        "tl_status": "Статус",
                        "Кількість": "Кількість заходів",
                    },
                    text_auto=True,
                )
                fig_tl2.update_traces(textfont_size=10, textposition="inside")
                fig_tl2.update_layout(
                    legend_title_text="Статус виконання",
                    legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0),
                )
                fig_tl2.update_layout(
                    **CHART_LAYOUT,
                    height=360,
                    xaxis=dict(showgrid=False, tickangle=-20),
                    yaxis=dict(showgrid=True, gridcolor="#F7F9FC"),
                )
                apply_safe_plotly_layout(fig_tl2, has_legend=True)
                render_plotly_chart(fig_tl2, use_container_width=True)
            else:
                st.info("Дані про терміни виконання заходів відсутні.")


    # ============================================================
    # СЕКЦІЯ: ЗА РОЗРІЗОМ — ФІНАНСИ ТА ТАБЛИЦІ
    # ============================================================

    # Фінансовий блок.
    if finance_context is not None:
        _activate_dashboard_context(finance_context)
        with finance_content:
            finance_year = int(selected_finance_year)
            fin_measures = _prepare_dashboard_finance_measures(
                active,
                finance_year,
                annual_results=True,
            )
            fin_total = len(fin_measures)
            fin_db_rows = _finance_group_rows(fin_measures, "state")
            fin_mtd_rows = _finance_group_rows(fin_measures, "mtd")
            fin_other_rows = _finance_group_rows(fin_measures, "other")
            fin_no_rows = _finance_group_rows(fin_measures, "none")
            fin_budget_rows = _finance_group_rows(fin_measures, "budget")

            fin_db_count = len(fin_db_rows)
            fin_mtd_count = len(fin_mtd_rows)
            fin_other_count = len(fin_other_rows)
            fin_no_count = len(fin_no_rows)
            fin_budget_values = pd.to_numeric(
                fin_budget_rows.get("_finance_plan_bln", pd.Series(dtype=float)),
                errors="coerce",
            ).dropna()
            fin_budget_sum = float(fin_budget_values.sum()) if not fin_budget_values.empty else None
            fin_budget_count = len(fin_budget_rows)
            finance_year_note = f"Фінансові дані за {finance_year} рік. "

            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">💰 Фінансування заходів</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="section-subtitle">{finance_year_note}'
                'Фактичні суми — з фінансового Excel. Еластичність враховує річний бал виконання з МіО.</div>',
                unsafe_allow_html=True,
            )

            @st.fragment
            def render_finance_detail():
                valid_finance_details = {"state", "mtd", "other", "none", "budget"}
                selected_finance_detail = render_kpi_grid(
                    [
                        {"key": "state", "title": "Заходів з Держбюджетом", "count": fin_db_count,
                         "percent": pct_value(fin_db_count, fin_total), "color": "kpi-blue"},
                        {"key": "mtd", "title": "Заходів з МТД / партнерами", "count": fin_mtd_count,
                         "percent": pct_value(fin_mtd_count, fin_total), "color": "kpi-green"},
                        {"key": "other", "title": "Небюджетні / інші джерела", "count": fin_other_count,
                         "percent": pct_value(fin_other_count, fin_total), "color": "kpi-yellow"},
                        {"key": "none", "title": "Без фінансування", "count": fin_no_count,
                         "percent": pct_value(fin_no_count, fin_total), "color": "kpi-gray"},
                        {"key": "budget", "title": f"Бюджет ДБ {finance_year} (млрд грн)",
                         "count": _finance_amount_text(fin_budget_sum) if fin_budget_sum is not None else "—",
                         "percent": f"{fin_budget_count} з {fin_total} заходів мають числовий план", "color": "kpi-blue"},
                    ],
                    interactive=True,
                    query_key="finance_kpi",
                )

                if selected_finance_detail in valid_finance_details:
                    detail_labels = {
                        "state": "Заходи з державним бюджетом",
                        "mtd": "Заходи з МТД / коштами партнерів",
                        "other": "Заходи з небюджетними / іншими джерелами",
                        "none": "Заходи без визначеного фінансування",
                        "budget": f"Заходи з числовим планом державного бюджету за {finance_year} рік",
                    }
                    detail_rows = _finance_group_rows(fin_measures, selected_finance_detail)
                    st.markdown(
                        f'<div class="section-title" style="margin-top:18px;">{detail_labels[selected_finance_detail]}</div>',
                        unsafe_allow_html=True,
                    )
                    if detail_rows.empty:
                        st.info("Заходів у цій категорії за обраними параметрами немає.")
                    else:
                        render_dashboard_table(
                            _finance_detail_display(detail_rows, finance_year, selected_finance_detail),
                            hide_index=True,
                            variant="finance",
                        )
                        amount_prefix = "_finance_other" if selected_finance_detail in {"mtd", "other"} else "_finance"
                        detail_plan_values = pd.to_numeric(
                            detail_rows[f"{amount_prefix}_plan_bln"], errors="coerce"
                        ).dropna()
                        detail_fact_values = pd.to_numeric(
                            detail_rows[f"{amount_prefix}_fact_bln"], errors="coerce"
                        ).dropna()
                        detail_plan_sum = float(detail_plan_values.sum()) if not detail_plan_values.empty else None
                        detail_fact_sum = float(detail_fact_values.sum()) if not detail_fact_values.empty else None
                        st.caption(
                            f"Унікальних заходів: {detail_rows['code'].nunique()}. "
                            f"Сума плану: {_finance_amount_text(detail_plan_sum)} млрд грн; "
                            f"сума факту: {_finance_amount_text(detail_fact_sum)} млрд грн. "
                            "Суми обчислено до форматування рядків."
                        )
                    st.button(
                        "← Повернутися",
                        key="dashboard_finance_detail_back_v1",
                        on_click=set_kpi_selection,
                        args=("finance_kpi", ""),
                    )

            render_finance_detail()

            st.markdown('<div style="margin-top:18px;"></div>', unsafe_allow_html=True)

            fin_col1, fin_col2 = st.columns([1, 1.5])
            with fin_col1:
                fin_donut_data = (fin_measures["_finance_types"]
                    .map(lambda categories: " + ".join(categories))
                    .value_counts()
                    .rename_axis("Тип")
                    .reset_index(name="Кількість")
                ) if not fin_measures.empty else pd.DataFrame()
                if not fin_donut_data.empty:
                    FIN_COLORS = {
                        "Державний бюджет": "#005BBB",
                        "МТД / кошти партнерів": "#00A8A8",
                        "Небюджетні / інші": "#FF7A45",
                        "Без фінансування": "#8A96A8",
                    }
                    fig_donut = px.pie(
                        fin_donut_data,
                        names="Тип",
                        values="Кількість",
                        hole=0.52,
                        color="Тип",
                        color_discrete_map=FIN_COLORS,
                        labels={"Тип": "Джерело фінансування", "Кількість": "Кількість заходів"},
                    )
                    fig_donut.update_traces(
                        textfont_size=11,
                        textposition="outside",
                        texttemplate="%{label}: %{percent:.1%}",
                        marker=dict(line=dict(color="#ffffff", width=2)),
                    )
                    fig_donut.update_layout(uniformtext_minsize=9, uniformtext_mode="hide")
                    fig_donut.update_layout(
                        **CHART_LAYOUT,
                        title=dict(text="Структура джерел фінансування", font=dict(size=14, color="#032A63"), x=0),
                        height=340,
                        showlegend=True,
                    )
                    apply_safe_plotly_layout(fig_donut, has_legend=True)
                    render_plotly_chart(fig_donut, use_container_width=True)
                else:
                    st.info("Даних про фінансування за обраними фільтрами немає.")

            with fin_col2:
                goal_budget_source = fin_measures[
                    pd.to_numeric(fin_measures["_finance_plan_bln"], errors="coerce") > 0
                ].copy() if not fin_measures.empty else pd.DataFrame()
                if not goal_budget_source.empty and "goal_code" in goal_budget_source.columns:
                    goal_budget = (
                        goal_budget_source
                        .groupby("goal_code", dropna=False)
                        .agg(
                            Бюджет=("_finance_plan_bln", "sum"),
                            Заходів=("code", "nunique"),
                        )
                        .reset_index()
                    )
                    goal_budget["_sort"] = goal_budget["goal_code"].apply(code_sort_key)
                    goal_budget = goal_budget.sort_values("_sort")
                    goal_budget["label"] = goal_budget["goal_code"].astype(str)
                    fig_budget_bar = px.bar(
                        goal_budget,
                        x="label",
                        y="Бюджет",
                        text=goal_budget["Бюджет"].apply(lambda value: _finance_amount_text(value, 3)),
                        hover_data={"Заходів": True},
                        color="Бюджет",
                        color_continuous_scale=["#BFD3F2", "#005BBB"],
                        labels={"label": "Стратегічна ціль", "Бюджет": "млрд грн"},
                    )
                    fig_budget_bar.update_traces(textposition="outside", textfont_size=10, marker_line_width=0)
                    fig_budget_bar.update_layout(
                        **CHART_LAYOUT,
                        title=dict(
                            text=f"Бюджет ДБ {finance_year} за стратегічними цілями (млрд грн)",
                            font=dict(size=14, color="#032A63"),
                            x=0,
                        ),
                        height=300,
                        xaxis=dict(showgrid=False, tickangle=0),
                        yaxis=dict(showgrid=True, gridcolor="#F7F9FC", title="млрд грн"),
                        coloraxis_showscale=False,
                        margin=dict(l=10, r=10, t=40, b=40),
                    )
                    render_plotly_chart(fig_budget_bar, use_container_width=True)
                    st.caption("Лише унікальні заходи з наявним числовим планом бюджету.")
                else:
                    st.info(f"Числових даних про бюджет ДБ {finance_year} за обраними фільтрами немає.")

            st.markdown("<hr class='vis-separator'>", unsafe_allow_html=True)

            elasticity_source = pd.concat([
                fin_measures.assign(_source=label, _elasticity_num=pd.to_numeric(fin_measures[column], errors="coerce"))
                for label, column in (
                    ("Держбюджет", "_finance_elasticity"),
                    ("МТД та інші джерела", "_finance_other_elasticity"),
                )
            ], ignore_index=True) if not fin_measures.empty else fin_measures
            if not elasticity_source.empty:
                elasticity_source = elasticity_source.dropna(subset=["_elasticity_num"])
            if elasticity_source.empty:
                st.info(
                    "Для розрахунку еластичності потрібні фактичні суми та річний бал виконання."
                )
            else:
                elasticity_by_goal = (
                    elasticity_source
                    .groupby(["goal_code", "strategic_goal", "_source"], dropna=False)
                    .agg(
                        Середній_коефіцієнт=("_elasticity_num", "mean"),
                        Заходів=("code", "nunique"),
                    )
                    .reset_index()
                )
                elasticity_by_goal["_sort"] = elasticity_by_goal["goal_code"].apply(code_sort_key)
                elasticity_by_goal = elasticity_by_goal.sort_values("_sort")
                elasticity_by_goal["label"] = elasticity_by_goal["goal_code"].astype(str)
                fig_elasticity = px.bar(
                    elasticity_by_goal,
                    x="label",
                    y="Середній_коефіцієнт",
                    text=elasticity_by_goal["Середній_коефіцієнт"].apply(lambda value: f"{value:.2f}"),
                    hover_data={"strategic_goal": True, "Заходів": True},
                    labels={
                        "label": "Стратегічна ціль", "_source": "Джерело",
                        "Середній_коефіцієнт": "Середній коефіцієнт еластичності",
                        "strategic_goal": "Назва стратегічної цілі",
                    },
                    color="_source", barmode="group",
                    color_discrete_map={"Держбюджет": "#005BBB", "МТД та інші джерела": "#138A78"},
                )
                fig_elasticity.update_traces(textposition="outside", marker_line_width=0)
                fig_elasticity.add_hline(
                    y=1.0,
                    line_dash="dash",
                    line_color="#F4B400",
                    annotation_text="Баланс 1,0",
                    annotation_position="top left",
                )
                fig_elasticity.update_layout(
                    **CHART_LAYOUT,
                    title=dict(
                        text=f"Коефіцієнт еластичності за стратегічними цілями · {finance_year}",
                        font=dict(size=14, color="#032A63"),
                        x=0,
                    ),
                    height=340,
                    xaxis=dict(showgrid=False),
                    yaxis=dict(showgrid=True, gridcolor="#F7F9FC", title="Коефіцієнт"),
                    coloraxis_showscale=False,
                    margin=dict(l=10, r=10, t=50, b=40),
                )
                render_plotly_chart(fig_elasticity, use_container_width=True)
                st.caption(
                    "1,0 — фінансування відповідає результату; понад 1,0 — освоєння випереджає "
                    "результат; менше 1,0 — результат випереджає витрати."
                )

            st.markdown("<hr class='vis-separator'>", unsafe_allow_html=True)

            if not fin_measures.empty:
                plan_review = fin_measures.loc[fin_measures["_finance_plan_review"].map(bool)]
                for _, row in plan_review.iterrows():
                    st.caption(
                        f"План потребує звірки · {row['code']} · КПКВК {row['_finance_kpkvk']} · "
                        f"у СМ зазначено «{row['_finance_plan_review']}»."
                    )
            kpkvk_table = dashboard_finance_v2.budget_program_ranking(fin_measures, selected_kpkvk)
            if not kpkvk_table.empty:
                kpkvk_table.index = kpkvk_table.index + 1
                kpkvk_display = kpkvk_table.copy()
                kpkvk_display[f"План {finance_year} (млрд грн)"] = kpkvk_display["План"].apply(_finance_amount_text)
                kpkvk_display[f"Факт {finance_year} (млрд грн)"] = kpkvk_display["Факт"].apply(_finance_amount_text)
                st.markdown(
                    '<div class="section-title" style="margin-top:0;">Топ КПКВК за кількістю заходів</div>',
                    unsafe_allow_html=True,
                )
                render_dashboard_table(
                    kpkvk_display[[
                        "КПКВК",
                        "Бюджетна програма",
                        "Заходів",
                        f"План {finance_year} (млрд грн)",
                        f"Факт {finance_year} (млрд грн)",
                    ]],
                    hide_index=False,
                    table_width="100%",
                    variant="finance",
                    header_alignment="center",
                    column_alignments={
                        "КПКВК": "center",
                        "Бюджетна програма": "left",
                        "Заходів": "center",
                        f"План {finance_year} (млрд грн)": "center",
                        f"Факт {finance_year} (млрд грн)": "center",
                    },
                )
                st.caption(
                    "Кожен захід враховано один раз у кожній пов’язаній програмі. План і факт за спільними КПКВК без розподілу сум показано лише в загальному підсумку."
                )
            else:
                st.info("КПКВК за обраними параметрами не визначено.")

            st.markdown("</div>", unsafe_allow_html=True)

    # Таблиця фінансових даних.
    if finance_context is not None:
        _activate_dashboard_context(finance_context)
        with finance_content:
            finance_year = int(selected_finance_year)
            fin_measures = _prepare_dashboard_finance_measures(
                active,
                finance_year,
                annual_results=True,
            )
            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">Таблиця заходів: фінансові дані</div>', unsafe_allow_html=True)
            st.markdown(
                f'<div class="section-subtitle">Фінансові відомості за {finance_year} рік; '
                'стан виконання та еластичність враховують річний бал заходу з МіО.</div>',
                unsafe_allow_html=True,
            )
            financed_table_rows = fin_measures[
                fin_measures["_finance_types"].apply(
                    lambda values: isinstance(values, list)
                    and any(value != "Без фінансування" for value in values)
                )
            ].copy() if not fin_measures.empty else pd.DataFrame()

            identifiers = ["Код", "Захід", "Головний ССП", "Статус виконання"]
            state_columns = [
                "КПКВК", f"ДБ · План {finance_year}, млрд грн", f"ДБ · Факт {finance_year}, млрд грн",
                "ДБ · % фінансового виконання", "ДБ · Коефіцієнт еластичності",
            ]
            other_columns = [
                "МТД та інші · Джерело", f"МТД та інші · План {finance_year}, млрд грн",
                f"МТД та інші · Факт {finance_year}, млрд грн", "МТД та інші · % фінансового виконання",
                "МТД та інші · Коефіцієнт еластичності", "МТД та інші · Примітка до плану",
            ]
            score_column = "Стан виконання заходу, %"
            finance_display = _finance_detail_display(financed_table_rows, finance_year)
            if not finance_display.empty:
                finance_display = finance_display[identifiers + [score_column] + state_columns + other_columns]

            render_dashboard_table(
                finance_display,
                hide_index=True,
                empty_message="За обраними параметрами заходів із фінансуванням немає.",
                max_cell_height=72,
                table_width="fit-columns",
                column_widths={
                    "Код": 82, "Захід": 220, "Головний ССП": 105,
                    "Статус виконання": 130, score_column: 145,
                    **dict(zip(state_columns, [100, 125, 125, 135, 135])),
                    **dict(zip(other_columns, [180, 125, 125, 135, 135, 220])),
                },
                scroll_columns={"Захід", other_columns[-1]},
                variant="finance",
                metric_columns={score_column: "blue", state_columns[3]: "blue", other_columns[3]: "blue"},
                header_alignment="center",
                column_alignments={column: "center" for column in [score_column, *state_columns, *other_columns[1:5]]},
                column_groups={
                    "Ідентифікація": {"columns": identifiers, "color": "navy"},
                    "Результативність": {"columns": [score_column], "color": "light-blue"},
                    "Державний бюджет": {"columns": state_columns, "color": "blue"},
                    "МТД та інші джерела": {"columns": other_columns, "color": "light-blue"},
                },
            )
            st.markdown("</div>", unsafe_allow_html=True)

    # Проблемні заходи — v3 attention signals, not an execution <75 threshold.
    if breakdown_context is not None:
        _activate_dashboard_context(breakdown_context)
        with breakdown_content:
            with st.expander("Проблемні заходи", expanded=False):
                problem_mask = dashboard_risk_v2.attention_mask(active)
                risk_table = active.loc[problem_mask].copy()
                if risk_table.empty:
                    st.success("Заходів із суттєвими v3 attention signals за обраний період не виявлено.")
                else:
                    def _attention_reason(row):
                        parts = []
                        if row.get("risk_level") in dashboard_risk_v2.RISKY_LEVELS:
                            parts.append(clean(row.get("risk_reason")) or clean(row.get("risk_explanation")))
                        if bool(row.get("missing_required_submission")):
                            parts.append("Відсутнє обов’язкове подання за активний квартал.")
                        if bool(row.get("final_missing_result")):
                            parts.append("Захід завершився без валідного фінального результату.")
                        if bool(row.get("data_quality_conflict")):
                            parts.append(clean(row.get("data_quality_message")) or "Конфлікт даних.")
                        if clean(row.get("forecast_kind")) == "final" and not bool(row.get("result_achieved")):
                            parts.append("Фінальний результат не досягнуто.")
                        return " ".join(dict.fromkeys(p for p in parts if p))
                    risk_table["Причина / пояснення"] = risk_table.apply(_attention_reason, axis=1)
                    problem_display = risk_table.rename(columns={
                        "period_label":"Період", "code":"Код", "name":"Захід", "indicator":"Індикатор",
                        "department":"Головний ССП", "status_display":"Статус", "execution_score":"Виконання, %",
                        "forecast_attainment_pct":"Прогнозоване досягнення, %", "pace_sufficiency_pct":"Достатність темпу, %",
                        "risk_level":"Ризик",
                    })
                    render_dashboard_table(
                        problem_display[["Період","Код","Захід","Індикатор","Головний ССП","Статус",
                                         "Виконання, %","Прогнозоване досягнення, %","Достатність темпу, %",
                                         "Ризик","Причина / пояснення"]],
                        hide_index=True, max_cell_height=76, table_width="fit-columns",
                        column_widths={
                            "Період": 82, "Код": 90, "Захід": 220, "Індикатор": 220,
                            "Головний ССП": 95, "Статус": 150, "Виконання, %": 110,
                            "Прогнозоване досягнення, %": 150, "Достатність темпу, %": 140,
                            "Ризик": 140, "Причина / пояснення": 240,
                        },
                        scroll_columns={"Захід","Індикатор","Причина / пояснення"},
                        formatters={
                            "Виконання, %": lambda value: _format_table_number(value, 2),
                            "Прогнозоване досягнення, %": lambda value: _format_table_number(value, 2),
                            "Достатність темпу, %": lambda value: _format_table_number(value, 2),
                        },
                        variant="problems",
                        metric_columns={"Виконання, %": "blue", "Прогнозоване досягнення, %": "blue", "Достатність темпу, %": "blue"},
                        status_columns={"Статус"},
                        risk_columns={"Ризик"},
                        column_groups={
                            "Ідентифікація": {"columns": ["Період", "Код", "Захід", "Індикатор", "Головний ССП"], "color": "navy"},
                            "Виконання": {"columns": ["Статус", "Виконання, %", "Прогнозоване досягнення, %", "Достатність темпу, %"], "color": "blue"},
                            "Ризик": {"columns": ["Ризик", "Причина / пояснення"], "color": "red"},
                        },
                        header_alignment="center",
                        column_alignments={
                            "Головний ССП": "center",
                            "Виконання, %": "center",
                            "Прогнозоване досягнення, %": "center",
                            "Достатність темпу, %": "center",
                            "Ризик": "center",
                        },
                        row_class_fn=_signal_risk_row_class,
                        signal_edges=True,
                    )
                    st.caption("Для I кварталу прогнозні risk signals є попередніми; для IV кварталу показуються фінальні результати, а не прогнозний ризик.")

    # Shared-v3 regression contracts retained in code after removing the user-facing methodology block:
    # Перенесений historical result не створює нового increment; trajectory remains observation-based.
    # Для організаційних агрегатів спільний захід відображається у кожного головного виконавця, а його вага ділиться між ними порівну.
    # Повна таблиця заходів у зрізі — shared v3 fields.
    if breakdown_context is not None:
        _activate_dashboard_context(breakdown_context)
        with breakdown_content:
            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            st.markdown('<div class="section-title">Повна таблиця заходів у зрізі</div>', unsafe_allow_html=True)
            full = active.copy()
            full["Причина / пояснення"] = full.apply(
                lambda row: clean(row.get("risk_reason")) or clean(row.get("data_quality_message")) or clean(row.get("final_outcome")),
                axis=1,
            )
            full = full.rename(columns={
                "period_label":"Період", "code":"Код", "name":"Захід", "indicator":"Індикатор",
                "unit":"Одиниця виміру", "product_type":"Тип продукту", "department":"Головний ССП",
                "source_national":"Джерело даних", "start_period":"Початок", "end_period":"Кінець",
                "annual_target":"Річний план", "actual":"Факт", "status_display":"Статус",
                "execution_score":"Виконання, %",
                "forecast_attainment_pct":"Прогнозоване досягнення, %", "pace_sufficiency_pct":"Достатність темпу, %",
                "risk_level":"Ризик",
            })
            columns = ["Період","Код","Захід","Індикатор","Одиниця виміру","Тип продукту","Головний ССП",
                       "Джерело даних","Початок","Кінець","Річний план","Факт","Статус","Виконання, %",
                       "Прогнозоване досягнення, %","Достатність темпу, %","Ризик","Причина / пояснення"]
            render_dashboard_table(
                full[columns], hide_index=True, max_cell_height=76, table_width="fit-columns",
                column_widths={"Період":100,"Код":110,"Захід":300,"Індикатор":300,"Одиниця виміру":155,
                               "Тип продукту":170,"Головний ССП":120,"Джерело даних":300,"Початок":145,"Кінець":145,
                               "Річний план":145,"Факт":145,"Статус":180,"Виконання, %":125,
                               "Прогнозоване досягнення, %":180,"Достатність темпу, %":165,"Ризик":165,
                               "Причина / пояснення":300},
                scroll_columns={"Захід","Індикатор","Джерело даних","Причина / пояснення"},
                formatters={
                    "Джерело даних": _dashboard_source_display,
                    "Виконання, %": lambda value: _format_table_number(value, 2),
                    "Прогнозоване досягнення, %": lambda value: _format_table_number(value, 2),
                    "Достатність темпу, %": lambda value: _format_table_number(value, 2),
                },
                variant="wide",
                metric_columns={"Виконання, %": "blue", "Прогнозоване досягнення, %": "blue", "Достатність темпу, %": "blue"},
                enforce_column_widths=True,
                status_columns={"Статус"},
                risk_columns={"Ризик"},
                header_alignment="center",
                column_alignments={
                    "Одиниця виміру": "center",
                    "Тип продукту": "center",
                    "Головний ССП": "center",
                    "Початок": "center",
                    "Кінець": "center",
                    "Річний план": "center",
                    "Факт": "center",
                    "Статус": "center",
                    "Виконання, %": "center",
                    "Прогнозоване досягнення, %": "center",
                    "Достатність темпу, %": "center",
                    "Ризик": "center",
                },
            )
            st.markdown("</div>", unsafe_allow_html=True)

    if snapshot_context is not None and snapshot_monitoring_available:
        _activate_dashboard_context(snapshot_context)

    def _trajectory_number(value):
        text = clean(value).replace("\u00a0", " ").replace(" ", "").replace(",", ".")
        match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
        if not match:
            return None
        try:
            return float(match.group(0))
        except ValueError:
            return None


    def _geometric_path(start_year, start_value, end_year, end_value):
        """Year-by-year geometric path, matching the annual-rate idea used by MіО."""
        try:
            start_year, end_year = int(start_year), int(end_year)
            start_value, end_value = float(start_value), float(end_value)
        except (TypeError, ValueError):
            return {}
        years = end_year - start_year
        if years <= 0 or start_value <= 0 or end_value <= 0:
            return {}
        rate = (end_value / start_value) ** (1.0 / years)
        return {year: start_value * (rate ** (year - start_year)) for year in range(start_year, end_year + 1)}


    def _indicator_trajectory_rows():
        """Індикатори для графіків із урахуванням поточної сукупності фільтрів.

    ССП/Ціль/Завдання застосовуються безпосередньо до індикаторів. Фільтри,
    які існують лише на рівні заходів (тип продукту, статус, фінансування,
    КПКВК, заступник), звужують індикатори до Цілей/Завдань, що реально
    залишилися у відфільтрованому наборі Dashboard.
    """
        indicators = strat_df[
            strat_df["object_type"].isin(["goal_indicator", "task_indicator"])
        ].copy()
        if indicators.empty:
            return indicators

        indicators = indicators[
            indicators["indicator"].astype(str).str.strip().ne("")
        ].copy()

        if selected_department_indices:
            wanted = {str(x) for x in selected_department_indices}
            indicators = indicators[indicators.apply(
                lambda row: bool(
                    wanted.intersection(
                        set(split_department_indices(row.get("resp_main", "")))
                        | set(split_department_indices(row.get("resp_co_1", "")))
                        | set(split_department_indices(row.get("resp_co_2", "")))
                    )
                ),
                axis=1,
            )]

        if selected_goals:
            wanted_goals = {str(v).strip() for v in selected_goals}
            indicators = indicators[
                indicators["parent_goal_code"].astype(str).str.strip().isin(wanted_goals)
            ]

        if selected_tasks:
            wanted_tasks = {str(v).strip() for v in selected_tasks}
            indicators = indicators[
                indicators["parent_task_code"].astype(str).str.strip().isin(wanted_tasks)
            ]

        measure_only_filters = any([
            bool(selected_product_types),
            bool(selected_deputies),
            bool(selected_statuses),
            bool(selected_financing),
            bool(selected_kpkvk),
        ])
        if measure_only_filters and not indicators.empty:
            active_goal_codes = set()
            active_task_codes = set()
            if isinstance(active, pd.DataFrame) and not active.empty:
                if "goal_code" in active.columns:
                    active_goal_codes = set(active["goal_code"].astype(str).str.strip())
                if "task_code" in active.columns:
                    active_task_codes = set(active["task_code"].astype(str).str.strip())
            indicators = indicators[indicators.apply(
                lambda row: (
                    (clean(row.get("object_type")) == "goal_indicator"
                     and clean(row.get("parent_goal_code")) in active_goal_codes)
                    or
                    (clean(row.get("object_type")) == "task_indicator"
                     and clean(row.get("parent_task_code")) in active_task_codes)
                ),
                axis=1,
            )]

        if indicators.empty:
            return indicators

        indicators["_sort_code"] = indicators["code"].apply(code_sort_key)
        indicators["_sort_indicator"] = indicators["indicator"].astype(str).str.casefold()
        return indicators.sort_values(
            ["_sort_code", "_sort_indicator"], kind="stable"
        ).drop(columns=["_sort_code", "_sort_indicator"]).copy()


    def _build_indicator_trajectory(row):
        code = clean(row.get("code"))
        indicator_name = clean(row.get("indicator"))
        code_key, indicator_key = monitoring_data.indicator_identity_key(code, indicator_name)

        # Фіксована база необхідної траєкторії — останній доступний
        # історичний факт, що походить зі стратегічної матриці, а не із системи
        # моніторингу. Нові monitoring facts залишаються фактичними
        # спостереженнями на синій лінії, але більше не пересувають anchor.
        historical_actual = {}
        for year, col in [(2021, "base_2021"), (2024, "fact_2024"), (2025, "fact_2025")]:
            value = _trajectory_number(row.get(col))
            if value is not None:
                historical_actual[year] = value

        historical_numeric = sorted(
            (int(year), float(value))
            for year, value in historical_actual.items()
            if value is not None
        )
        anchor_year = historical_numeric[-1][0] if historical_numeric else None
        anchor_value = historical_numeric[-1][1] if historical_numeric else None

        actual = dict(historical_actual)
        req = _indicator_requests_effective.copy()
        if not req.empty:
            req = req[req.apply(
                lambda item: monitoring_data.indicator_identity_key(
                    item.get("strat_code", ""), item.get("indicator_name", "")
                ) == (code_key, indicator_key),
                axis=1,
            )].copy()
            if not req.empty:
                req["_year"] = pd.to_numeric(req.get("year"), errors="coerce")
                req["_value"] = req.apply(
                    lambda r: _trajectory_number(r.get("numeric_value"))
                    if _trajectory_number(r.get("numeric_value")) is not None
                    else _trajectory_number(r.get("value_text")),
                    axis=1,
                )
                req["_date"] = pd.to_datetime(req.get("as_of_date"), errors="coerce")
                req["_submitted"] = pd.to_datetime(
                    req.get("submitted_at"), errors="coerce", utc=True
                )
                req["_id"] = pd.to_numeric(req.get("id"), errors="coerce").fillna(-1)
                req = req[req["_year"].notna() & req["_value"].notna()].copy()
                if not req.empty:
                    latest = (
                        req.sort_values(
                            ["_year", "_date", "_submitted", "_id"],
                            na_position="first",
                        )
                        .groupby("_year", as_index=False, sort=False)
                        .tail(1)
                    )
                    for _, item in latest.iterrows():
                        actual[int(item["_year"])] = float(item["_value"])

        target_2028 = _trajectory_number(row.get("strategic_target_2028"))
        target_2034 = _trajectory_number(row.get("strategic_target_2034"))

        # Необхідна траєкторія фіксується від historical anchor і не
        # перебудовується після нових подань у системі моніторингу.
        required = {}
        required_rates = []
        if anchor_year is not None and anchor_value is not None and anchor_value > 0:
            if anchor_year < 2028 and target_2028 is not None and target_2028 > 0:
                segment = _geometric_path(
                    anchor_year, anchor_value, 2028, target_2028
                )
                required.update(segment)
                if segment:
                    required_rates.append((
                        anchor_year,
                        2028,
                        (target_2028 / anchor_value) ** (1 / (2028 - anchor_year)) - 1,
                    ))
                if target_2034 is not None and target_2034 > 0:
                    segment_2034 = _geometric_path(
                        2028, target_2028, 2034, target_2034
                    )
                    required.update(segment_2034)
                    if segment_2034:
                        required_rates.append((
                            2028,
                            2034,
                            (target_2034 / target_2028) ** (1 / 6) - 1,
                        ))
            elif anchor_year < 2034 and target_2034 is not None and target_2034 > 0:
                segment = _geometric_path(
                    anchor_year, anchor_value, 2034, target_2034
                )
                required.update(segment)
                if segment:
                    required_rates.append((
                        anchor_year,
                        2034,
                        (target_2034 / anchor_value) ** (1 / (2034 - anchor_year)) - 1,
                    ))

        # Backward-compatible placeholders for the local helper return shape.
        # The current-pace forecast is intentionally no longer calculated/rendered.
        forecast = {}
        current_rate = None

        return (
            actual,
            required,
            forecast,
            required_rates,
            current_rate,
            target_2028,
            target_2034,
            anchor_year,
            anchor_value,
        )


    def _trajectory_value_label(value):
        try:
            return f"{float(value):.2f}".replace(".", ",")
        except (TypeError, ValueError):
            return ""


    def _trajectory_marker_sizes(values, *, base=28, maximum=40):
        """Compact circles that still keep a two-decimal value readable inside."""
        sizes = []
        for value in values:
            label = _trajectory_value_label(value)
            sizes.append(min(maximum, max(base, 12 + len(label) * 3.5)))
        return sizes


    def _render_indicator_trajectory_section():
        indicators = _indicator_trajectory_rows()
        st.markdown(
            '<div class="section-title">Траєкторія індикаторів стратегічних цілей і завдань</div>',
            unsafe_allow_html=True,
        )
        if indicators.empty:
            st.info(
                "За застосованими фільтрами індикаторів Цілей/Завдань не знайдено."
            )
            return

        indicators = indicators.reset_index(drop=True)
        labels = [
            f"{clean(r.get('code'))} — {clean(r.get('indicator'))}"
            for _, r in indicators.iterrows()
        ]
        chosen = st.selectbox(
            "Індикатор для графіка",
            list(range(len(indicators))),
            format_func=lambda i: labels[i],
            key="dashboard_indicator_trajectory_choice",
        )
        row = indicators.iloc[int(chosen)]
        fact_unit, binary_meanings = indicator_binary_scale(row.get("unit"))
        binary_targets = indicator_binary_targets(row)
        direction_targets = indicator_direction_targets(row)
        if binary_meanings:
            st.markdown("**Планова оцінка динаміки (0/1)**")
            st.caption(f"0 — {binary_meanings[0]}. 1 — {binary_meanings[1]}.")
            if binary_targets:
                render_plotly_chart(indicator_binary_figure(binary_targets, binary_meanings), use_container_width=True)
            elif not direction_targets:
                st.info("Для цього індикатора планових оцінок 0/1 у матриці немає.")
        if direction_targets:
            st.markdown("**Напрям, передбачений планом**")
            render_plotly_chart(indicator_direction_figure(direction_targets), use_container_width=True)
        if binary_meanings or direction_targets:
            row = row.copy()
            for target in (*binary_targets, *direction_targets):
                row[target["field"]] = None
            if binary_meanings:
                row["unit"] = fact_unit
                # The strategic columns on this scale represent codes, not levels.
                row["strategic_target_2028"] = None
                row["strategic_target_2034"] = None
        (
            actual,
            required,
            forecast,
            required_rates,
            current_rate,
            t28,
            t34,
            anchor_year,
            anchor_value,
        ) = _build_indicator_trajectory(row)

        if not actual and t28 is None and t34 is None:
            if binary_meanings or direction_targets:
                return
            st.info(
                "Для цього індикатора немає числових даних, які можна коректно "
                "побудувати на лінійному графіку."
            )
            return

        if binary_meanings:
            st.markdown("**Фактичні значення показника**")
        elif direction_targets:
            st.markdown("**Числові факти й орієнтири**")
            st.caption("Синя лінія показує факти. Помаранчева веде до числового орієнтира, якщо його задано.")
        else:
            st.markdown(
                '<div class="section-subtitle">Синя лінія — фактичні значення. '
                'Помаранчева — необхідна траєкторія від останнього доступного історичного '
                'факту до орієнтирів 2028/2034. Нові факти, подані через систему '
                'моніторингу, не змінюють її стартову точку.</div>',
                unsafe_allow_html=True,
            )

        fact_color = "#005BBB"
        required_color = "#E66A00"
        target_border = "#8F3A00"

        fig = go.Figure()

        if actual:
            years = sorted(actual)
            values = [actual[y] for y in years]
            fig.add_trace(go.Scatter(
                x=years,
                y=values,
                mode="lines+markers+text",
                name="Фактичні значення",
                line=dict(color=fact_color, width=3),
                marker=dict(
                    color=fact_color,
                    size=_trajectory_marker_sizes(values),
                    symbol="circle",
                    line=dict(color="#FFFFFF", width=2),
                ),
                text=[_trajectory_value_label(value) for value in values],
                textposition="middle center",
                textfont=dict(color="#FFFFFF", size=7, family="Arial Black"),
                hovertemplate="Факт %{x}: %{y:.2f}<extra></extra>",
            ))

        if required:
            years = sorted(required)
            values = [required[y] for y in years]
            fig.add_trace(go.Scatter(
                x=years,
                y=values,
                mode="lines+markers+text",
                name="Необхідна траєкторія",
                line=dict(color=required_color, width=3),
                marker=dict(
                    color=required_color,
                    size=[
                        0 if anchor_year is not None and y == anchor_year
                        else _trajectory_marker_sizes(
                            [required[y]], base=26, maximum=38
                        )[0]
                        for y in years
                    ],
                    symbol="circle",
                    line=dict(color="#FFFFFF", width=2),
                ),
                text=[
                    "" if anchor_year is not None and y == anchor_year
                    else _trajectory_value_label(required[y])
                    for y in years
                ],
                textposition="middle center",
                textfont=dict(color="#FFFFFF", size=7, family="Arial Black"),
                hovertemplate="Необхідно %{x}: %{y:.2f}<extra></extra>",
            ))


        if t28 is not None:
            target_label = _trajectory_value_label(t28)
            fig.add_trace(go.Scatter(
                x=[2028],
                y=[t28],
                mode="markers+text",
                marker=dict(
                    size=min(44, max(36, 14 + len(target_label) * 3.5)),
                    symbol="circle",
                    color=required_color,
                    line=dict(color=target_border, width=3),
                ),
                text=[target_label],
                textposition="middle center",
                textfont=dict(color="#FFFFFF", size=8, family="Arial Black"),
                name="Орієнтир 2028",
                hovertemplate="Орієнтир 2028: %{y:.2f}<extra></extra>",
            ))
        if t34 is not None:
            target_label = _trajectory_value_label(t34)
            fig.add_trace(go.Scatter(
                x=[2034],
                y=[t34],
                mode="markers+text",
                marker=dict(
                    size=min(44, max(36, 14 + len(target_label) * 3.5)),
                    symbol="circle",
                    color=required_color,
                    line=dict(color=target_border, width=3),
                ),
                text=[target_label],
                textposition="middle center",
                textfont=dict(color="#FFFFFF", size=8, family="Arial Black"),
                name="Орієнтир 2034",
                hovertemplate="Орієнтир 2034: %{y:.2f}<extra></extra>",
            ))

        years_in_chart = {*PLAN_YEARS, *actual, *required}
        if t28 is not None:
            years_in_chart.add(2028)
        if t34 is not None:
            years_in_chart.add(2034)
        fig.update_layout(
            height=470,
            xaxis=dict(title="Рік", dtick=1, range=[min(years_in_chart) - 0.35, max(years_in_chart) + 0.35]),
            yaxis=dict(title=clean(row.get("unit")) or "Значення"),
            legend=dict(
                orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0
            ),
            margin=dict(l=55, r=25, t=55, b=50),
        )
        render_plotly_chart(fig, use_container_width=True)

        rate_bits = []
        for sy, ey, rate in required_rates:
            rate_bits.append(
                f"потрібний середньорічний темп {sy}–{ey}: {rate*100:+.2f}%"
            )
        if not binary_meanings and anchor_year is not None and anchor_value is not None:
            rate_bits.insert(
                0,
                f"базова точка необхідної траєкторії: історичний факт {anchor_year} = "
                f"{_trajectory_value_label(anchor_value)}",
            )
        if rate_bits:
            st.caption(" · ".join(rate_bits))


    # Окремий керівний блок індикаторів Цілей/Завдань. Він використовує
    # фактичні подання та довгострокові орієнтири, але не змінює формули МіО.
    # Блок вставляється саме в секцію «Динаміка», а не в кінець сторінки.
    if dynamics_context is not None:
        _activate_dashboard_context(dynamics_context)
        with dynamics_content:
            st.markdown('<div class="section-card">', unsafe_allow_html=True)
            _render_indicator_trajectory_section()
            st.markdown('</div>', unsafe_allow_html=True)


render_page_content()
render_footer()
