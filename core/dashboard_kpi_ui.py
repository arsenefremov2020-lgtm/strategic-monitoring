"""Native controls over the original dashboard KPI card layout."""

from html import escape

import streamlit as st


_CARD_CONTROL_CSS = """
<style>
.st-key-dashboard_kpis_kpi, .st-key-dashboard_kpis_finance_kpi {
    display:grid;
    grid-template-columns:repeat(5,minmax(0,1fr));
    gap:clamp(8px,1.2vw,14px);
    align-items:stretch;
    margin:6px 0 4px;
}
.st-key-dashboard_kpis_kpi > *, .st-key-dashboard_kpis_finance_kpi > * {
    min-width:0;
}
[class*="st-key-dashboard_kpi_card_"] {
    position:relative;
    display:grid;
    grid-template-columns:minmax(0,1fr);
    align-items:stretch;
}
[class*="st-key-dashboard_kpi_card_"] > [data-testid="stElementContainer"]:has(.stHtml),
[class*="st-key-dashboard_kpi_card_"] .stHtml,
[class*="st-key-dashboard_kpi_card_"] .stHtml > [aria-hidden] {
    display:contents;
}
[class*="st-key-dashboard_kpi_card_"] > [data-testid="stElementContainer"]:has(.stButton) {
    position:absolute;
    inset:0;
    z-index:1;
    margin:0;
}
[class*="st-key-dashboard_kpi_card_"] .stButton,
[class*="st-key-dashboard_kpi_card_"] button {width:100%;height:100%;}
[class*="st-key-dashboard_kpi_card_"] button {opacity:0;}
[class*="st-key-dashboard_kpi_card_"]:has(button:hover) .kpi-card {
    transform:translateY(-2px);
    box-shadow:0 8px 18px rgba(15,23,42,.10);
}
[class*="st-key-dashboard_kpi_card_"]:has(button:focus-visible) .kpi-card {
    outline:2px solid #005BBB;
    outline-offset:2px;
}
@media (max-width:900px) {
    .st-key-dashboard_kpis_kpi, .st-key-dashboard_kpis_finance_kpi {
        grid-template-columns:repeat(3,minmax(0,1fr));
    }
}
@media (max-width:600px) {
    .st-key-dashboard_kpis_kpi, .st-key-dashboard_kpis_finance_kpi {
        grid-template-columns:repeat(2,minmax(0,1fr));
    }
}
</style>
"""


def set_kpi_selection(query_key, key):
    st.session_state[f"dashboard_selected_{query_key}"] = key


def _toggle_kpi_selection(query_key, key):
    selected = st.session_state.get(f"dashboard_selected_{query_key}", "")
    set_kpi_selection(query_key, "" if selected == key else key)


def _card(item, active=False):
    selected_style = " kpi-active" if active else ""
    return (
        f'<div class="kpi-card {item["color"]}{selected_style}">'
        f'<div class="kpi-title">{escape(str(item["title"]))}</div>'
        f'<div class="kpi-value">{escape(str(item["count"]))}</div>'
        f'<div class="kpi-pct">{escape(str(item["percent"]))}</div></div>'
    )


def render_kpi_grid(items, *, interactive=False, query_key="kpi"):
    if not interactive:
        cards = "".join(_card(item) for item in items)
        st.markdown(f'<div class="kpi-grid">{cards}</div>', unsafe_allow_html=True)
        return ""

    selected = st.session_state.setdefault(
        f"dashboard_selected_{query_key}", st.query_params.get(query_key, "")
    )
    st.html(_CARD_CONTROL_CSS)
    with st.container(key=f"dashboard_kpis_{query_key}"):
        for item in items:
            key = item["key"]
            with st.container(key=f"dashboard_kpi_card_{query_key}_{key}"):
                st.html(f'<div aria-hidden="true">{_card(item, key == selected)}</div>')
                st.button(
                    f'{item["title"]} · {item["count"]} · {item["percent"]}',
                    key=f"dashboard_kpi_{query_key}_{key}", width="stretch",
                    on_click=_toggle_kpi_selection, args=(query_key, key),
                )
    return selected
