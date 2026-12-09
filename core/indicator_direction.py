"""Qualitative plan targets for the indicator trajectory panel."""
from __future__ import annotations

from html import escape
import re

import plotly.graph_objects as go

from core.config import PLAN_YEARS
from core.text_utils import raw_value

_DIRECTION_ALIASES = {
    "Зростання": ("більше", "більший", "зростає", "зростання", "збільшується", "збільшення"),
    "Стабільність": ("стабільно", "стабільний", "стабільність", "без змін", "на тому самому рівні"),
    "Зменшення": ("менше", "менший", "зменшується", "зменшення", "спадає", "спад"),
}
_DIRECTION_STYLE = {
    "Зменшення": ("triangle-down", "#5949a8"),
    "Стабільність": ("diamond", "#49657e"),
    "Зростання": ("triangle-up", "#006a92"),
}


_TARGET_FIELDS = (
    *((f"target_{year}", year, "Річний план") for year in PLAN_YEARS),
    ("strategic_target_2028", 2028, "Стратегічний орієнтир"),
    ("strategic_target_2034", 2034, "Стратегічний орієнтир"),
)
_BINARY_LEGEND_ITEM = re.compile(r"(?<![\w.,])([01])\s*[-–—:=]\s*")
_BINARY_VALUE = re.compile(r"([01])(?:[,.]0+)?")


def indicator_binary_scale(unit) -> tuple[str, dict[int, str]]:
    """Read a declared 0/1 scale while preserving the physical unit of historical facts."""
    text = raw_value(unit)
    items = list(_BINARY_LEGEND_ITEM.finditer(text))
    if len(items) != 2 or {item[1] for item in items} != {"0", "1"}:
        return text, {}
    meanings = {
        int(item[1]): " ".join(text[item.end():end].strip(" ,;\n.").split())
        for item, end in zip(items, [items[1].start(), len(text)])
    }
    if not all(meanings.values()):
        return text, {}
    return text[:items[0].start()].strip(" ,;\n"), meanings


def indicator_binary_targets(row) -> tuple[dict, ...]:
    if not indicator_binary_scale(row.get("unit"))[1]:
        return ()
    targets = []
    for field, year, scope in _TARGET_FIELDS:
        parsed = _BINARY_VALUE.fullmatch(raw_value(row.get(field)))
        if parsed:
            targets.append({"field": field, "year": year, "scope": scope, "score": int(parsed[1])})
    return tuple(targets)


def indicator_binary_figure(targets: tuple[dict, ...], meanings: dict[int, str]) -> go.Figure:
    figure = go.Figure()
    for scope, symbol in [("Стратегічний орієнтир", "diamond-open"), ("Річний план", "circle")]:
        points = [target for target in targets if target["scope"] == scope]
        if not points:
            continue
        figure.add_scatter(
            x=[point["year"] for point in points],
            y=[point["score"] for point in points],
            mode="markers",
            name=scope,
            marker=dict(color="#005BBB", symbol=symbol, size=16, line=dict(width=2)),
            customdata=[escape(meanings[point["score"]]) for point in points],
            hovertemplate="%{x} · %{fullData.name}<br>%{y} — %{customdata}<extra></extra>",
        )
    years = sorted({target["year"] for target in targets})
    if years:
        figure.update_xaxes(title="Рік", tickmode="array", tickvals=years,
                            range=[years[0] - 0.5, years[-1] + 0.5])
    figure.update_yaxes(title="Код динаміки", tickmode="array", tickvals=[0, 1], range=[-0.25, 1.25])
    figure.update_layout(
        height=230, margin=dict(l=45, r=20, t=15, b=45),
        showlegend=len(figure.data) > 1, legend=dict(orientation="h"),
    )
    return figure


def indicator_direction_targets(row) -> tuple[dict, ...]:
    """Return explicit directions with their source fields and target years."""
    targets = []
    for field, year, scope in _TARGET_FIELDS:
        raw = raw_value(row.get(field))
        value = " ".join(raw.casefold().split()).rstrip(".")
        for direction, aliases in _DIRECTION_ALIASES.items():
            if value in aliases:
                targets.append({"field": field, "year": year, "scope": scope, "direction": direction, "raw": raw})
                break
    return tuple(targets)


def indicator_direction_figure(targets: tuple[dict, ...]) -> go.Figure:
    """Plot qualitative targets as discrete markers on named lanes."""
    figure = go.Figure()
    for direction, (symbol, color) in _DIRECTION_STYLE.items():
        points = [target for target in targets if target["direction"] == direction]
        if not points:
            continue
        figure.add_scatter(
            x=[p["year"] for p in points],
            y=[direction] * len(points),
            mode="markers",
            name=direction,
            marker=dict(symbol=symbol, size=17, color=color, line=dict(color="white", width=1.5)),
            customdata=[[p["scope"], escape(p["raw"])] for p in points],
            hovertemplate="%{x} · %{customdata[0]}<br>У матриці: «%{customdata[1]}»<extra></extra>",
        )
    years = sorted({target["year"] for target in targets})
    if years:
        figure.update_xaxes(
            title="Рік",
            tickmode="array",
            tickvals=years,
            range=[years[0] - 0.5, years[-1] + 0.5],
        )
    figure.update_yaxes(
        type="category",
        categoryorder="array",
        categoryarray=list(_DIRECTION_STYLE),
        tickmode="array",
        tickvals=list(_DIRECTION_STYLE),
        range=[-0.5, len(_DIRECTION_STYLE) - 0.5],
    )
    figure.update_layout(height=250, showlegend=False, margin=dict(l=25, r=20, t=15, b=45))
    return figure
