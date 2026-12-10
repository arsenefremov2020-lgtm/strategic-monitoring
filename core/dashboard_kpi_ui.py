"""Dashboard KPI cards with in-page drill-down controls."""

from html import escape

import streamlit as st


_CARD_COLORS = {
    "kpi-blue": ("#E3EDFF", "#BFD3F2"),
    "kpi-green": ("#E4F5EC", "#1E9E57"),
    "kpi-red": ("#FBE5E5", "#DC4A4A"),
    "kpi-yellow": ("#FDF3D8", "#F4B400"),
    "kpi-gray": ("#F7F9FC", "#DCE4F0"),
}


def set_kpi_selection(query_key, key):
    st.session_state[f"dashboard_selected_{query_key}"] = key


def _toggle_kpi_selection(query_key, key):
    selected = st.session_state.get(f"dashboard_selected_{query_key}", "")
    set_kpi_selection(query_key, "" if selected == key else key)


def render_kpi_grid(items, *, interactive=False, query_key="kpi"):
    if not interactive:
        cards = []
        for item in items:
            cards.append(
                f'<div class="kpi-card {item["color"]}">'
                f'<div class="kpi-title">{escape(str(item["title"]))}</div>'
                f'<div class="kpi-value">{escape(str(item["count"]))}</div>'
                f'<div class="kpi-pct">{escape(str(item["percent"]))}</div></div>'
            )
        st.markdown(f'<div class="kpi-grid">{"".join(cards)}</div>', unsafe_allow_html=True)
        return ""

    selected = st.session_state.setdefault(
        f"dashboard_selected_{query_key}", st.query_params.get(query_key, "")
    )
    with st.container(key=f"dashboard_kpis_{query_key}"):
        rules = [
            f".st-key-dashboard_kpis_{query_key} button {{"
            " min-height:104px; color:#132238; border-radius:12px; }",
            f".st-key-dashboard_kpis_{query_key} button[kind=primary] {{"
            " outline:3px solid #4d8dff38; border-color:#4D8DFF; }",
        ]
        for item in items:
            background, border = _CARD_COLORS[item["color"]]
            card_key = f'{item["color"]}_{query_key}_{item["key"]}'
            rules.append(
                f".st-key-{card_key} button {{ background:{background}; border-color:{border}; }}"
            )
        st.markdown("<style>" + "".join(rules) + "</style>", unsafe_allow_html=True)
        row_width = max(1, (len(items) + 1) // 2)
        for start in range(0, len(items), row_width):
            row = items[start:start + row_width]
            for col, item in zip(st.columns(row_width), row):
                key = item["key"]
                active = key == selected
                with col, st.container(key=f'{item["color"]}_{query_key}_{key}'):
                    st.button(
                        f'{item["title"]}\n\n**{item["count"]}** · {item["percent"]}',
                        key=f"dashboard_kpi_{query_key}_{key}", width="stretch",
                        type="primary" if active else "secondary",
                        on_click=_toggle_kpi_selection, args=(query_key, key),
                    )
    return selected
