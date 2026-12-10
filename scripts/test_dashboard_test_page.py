"""Regression tests for the experimental Dashboard interface.

Pure/static checks only; no GitHub or Supabase writes are performed.
Run from repository root:
    python scripts/test_dashboard_test_page.py
"""
from __future__ import annotations

import ast
import re
import math
import sys
from types import SimpleNamespace
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config.npa_documents import CANONICAL_NPA_DOCUMENTS  # noqa: E402
from core import dashboard_execution  # noqa: E402
from core.dashboard_matrices import (  # noqa: E402
    GROUP_DEPUTY,
    GROUP_SSP,
    all_groups,
    heatmap_payload,
    matrix_dataset,
    mosaic_frame,
    status_color,
)
from core.dashboard_portfolio import (  # noqa: E402
    build_portfolio_summary,
    canonical_documents,
    goal_sections,
    structural_portfolio,
    build_portfolio_navigation,
)

REMOVED_PAGES = [
    "pages/0_Центр_задач.py",
    "pages/4_Картка_заходу_тест.py",
    "pages/B_Довідка.py",
    "pages/9_Розрахунки.py",
]


def _measure(i: int, *, ssp: int = 20, goal: str = "1", task: str = "1.1", source_global: str = "", source_national: str = "") -> dict:
    return {
        "object_type": "measure",
        "code": f"{goal}.{task.split('.')[-1]}.{i:04d}",
        "name": f"Measure {i}",
        "parent_goal_code": goal,
        "parent_goal_name": f"Goal {goal}",
        "parent_task_code": task,
        "parent_task_name": f"Task {task}",
        "resp_main": f"ССП {ssp}",
        "product_type": "НПА" if i % 2 else "Інше",
        "source_global": source_global,
        "source_national": source_national,
        "budget_kpkvk": f"{1000 + (i % 3)}",
        "financing_state_budget": "так" if i % 2 else "",
    }


def _snapshot_row(code: str, *, ssp: int, goal: str, task: str, status: str, execution: float | None) -> dict:
    return {
        "code": code,
        "parent_goal_code": goal,
        "parent_goal_name": f"Goal {goal}",
        "parent_task_code": task,
        "parent_task_name": f"Task {task}",
        "resp_main": f"ССП {ssp}",
        "status_display": status,
        "status": status,
        "execution_score": execution,
        "monitoring_conducted": True,
        "coverage_eligible": status not in {"Не настав час", "Втратило актуальність"},
        "submitted": status != "Не подано",
    }


def test_file_and_navigation_contract() -> None:
    prod = ROOT / "pages/2_Dashboard.py"
    test_page = ROOT / "pages/2_Дашборди_тест.py"
    assert prod.exists() and test_page.exists()
    for path in (prod, test_page):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        content = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "render_page_content")
        assert any(ast.unparse(decorator) == "st.fragment" for decorator in content.decorator_list)
    for rel in REMOVED_PAGES:
        assert not (ROOT / rel).exists(), rel

    roles = (ROOT / "config/roles.py").read_text(encoding="utf-8")
    navigation = (ROOT / "core/navigation.py").read_text(encoding="utf-8")
    page = test_page.read_text(encoding="utf-8")
    assert roles.count('"Дашборди (тест)"') == 2  # super-admin + ALL_PAGES only
    assert '"Дашборди (тест)": "pages/2_Дашборди_тест.py"' in navigation
    assert 'page_setup("Дашборди (тест)", page_name="Дашборди (тест)")' in page
    for removed in ("Центр задач", "Картка заходу (тест)", '"Довідка"', '"Розрахунки"'):
        assert removed not in roles
        assert removed not in navigation


def test_only_active_mode_is_built() -> None:
    page = (ROOT / "pages/2_Дашборди_тест.py").read_text(encoding="utf-8")
    assert "st.tabs(" not in page
    # The test page has a single mutually exclusive branch for all four contexts.
    assert "if active_analytic_mode == MODE_SNAPSHOT:" in page
    assert "elif active_analytic_mode == MODE_BREAKDOWN:" in page
    assert "elif active_analytic_mode == MODE_DYNAMICS:" in page
    assert "finance_context = _build_finance_context(selected_finance_year)" in page
    legacy_eager = "snapshot_context = _build_dashboard_context(snapshot_pairs)\nbreakdown_context = _build_dashboard_context(breakdown_pairs)"
    assert legacy_eager not in page
    # Presentation is explicitly snapshot-only.
    assert re.search(r"if presentation_mode:\n +active_analytic_mode = MODE_SNAPSHOT", page)


def test_structural_portfolio_and_canonical_npa() -> None:
    d1, d2 = CANONICAL_NPA_DOCUMENTS[:2]
    rows = [
        _measure(1, ssp=20, goal="1", task="1.1", source_global=f"{d1}; {d2}"),
        _measure(2, ssp=21, goal="1", task="1.2", source_national=d1),
        _measure(3, ssp=22, goal="2", task="2.1", source_global=f"Додатковий текст — {d2}"),
        _measure(4, ssp=23, goal="2", task="2.2", source_global="Не канонічний документ"),
    ]
    df = pd.DataFrame(rows)
    portfolio = structural_portfolio(df)
    docs = canonical_documents(portfolio)
    assert set(docs) == {d1, d2}
    summary = build_portfolio_summary(portfolio)
    assert summary["measure_count"] == 4
    assert summary["ssp_count"] == 4
    assert summary["goal_count"] == 2
    assert summary["task_count"] == 4
    assert summary["npa_count"] == 2

    # Structural filters use the same Dashboard filter implementation.
    narrowed = structural_portfolio(df, ssp=["21"], goals=["1"], tasks=["1.2"], product_types=["Інше"])
    assert narrowed["code"].tolist() == [rows[1]["code"]]


def test_large_portfolio_keeps_every_ssp_and_goal() -> None:
    rows = []
    for i in range(35):
        ssp = 20 + i
        goal = str(1 + (i % 4))
        task = f"{goal}.{1 + (i % 5)}"
        rows.append(_measure(i + 1, ssp=ssp, goal=goal, task=task))
    df = pd.DataFrame(rows)
    summary = build_portfolio_summary(df)
    assert summary["measure_count"] == 35
    assert summary["ssp_count"] == 35
    assert len(summary["ssps"]) == 35
    assert len(all_groups(df, GROUP_SSP)) == 35
    sections = goal_sections(df)
    assert sum(section["measure_count"] for section in sections) == 35
    assert math.isclose(sum(section["portfolio_share_pct"] for section in sections), 100.0, abs_tol=1e-9)

    page = (ROOT / "pages/2_Дашборди_тест.py").read_text(encoding="utf-8")
    ui = (ROOT / "core/dashboard_portfolio_ui.py").read_text(encoding="utf-8")
    css = (ROOT / "assets/dashboard_portfolio.css").read_text(encoding="utf-8")
    assert "build_portfolio_navigation(_structural_portfolio)" in page
    assert "render_portfolio_overview(_portfolio_summary, _portfolio_navigation)" in page
    assert "Ще +{remaining} цілі" in ui
    assert "dpt-measure-list" in css
    assert ".head(" not in (ROOT / "core/dashboard_matrices.py").read_text(encoding="utf-8")
    assert '"Інше"' not in (ROOT / "core/dashboard_matrices.py").read_text(encoding="utf-8")


def test_matrix_views_share_same_measure_population_and_canonical_execution() -> None:
    snapshot = pd.DataFrame([
        _snapshot_row("m1", ssp=20, goal="1", task="1.1", status="Виконано", execution=100.0),
        _snapshot_row("m2", ssp=20, goal="1", task="1.1", status="Частково виконано", execution=50.0),
        _snapshot_row("m3", ssp=21, goal="1", task="1.1", status="Не виконано", execution=0.0),
        _snapshot_row("m4", ssp=21, goal="1", task="1.2", status="Не настав час", execution=None),
        _snapshot_row("m5", ssp=22, goal="2", task="2.1", status="Виконано", execution=100.0),
    ])

    for grouping in (GROUP_SSP, GROUP_DEPUTY):
        dataset = matrix_dataset(snapshot, grouping)
        assert set(dataset["code"]) == set(snapshot["code"])
        assert dataset["code"].is_unique

        # Mosaic preserves every unique measure exactly once across status leaves for a goal.
        mosaic = mosaic_frame(dataset, "1")
        assert int(mosaic["measure_count"].sum()) == 4

        groups = all_groups(snapshot, grouping)
        heat = heatmap_payload(dataset, "1", groups)
        heat_count = sum(cell["measure_count"] for cell in heat["cells"].values())
        assert heat_count == 4

        # Every populated heat cell must exactly match canonical snapshot_execution on that subset.
        for task_code, _ in heat["tasks"]:
            for group in groups:
                cell = heat["cells"][(task_code, group)]
                subset = dataset[(dataset["goal_code"] == "1") & (dataset["task_code"] == task_code) & (dataset["group"] == group)]
                canonical = dashboard_execution.snapshot_execution(subset)
                expected = canonical["execution_by_measures"]
                actual = cell["execution"]
                if expected is None:
                    assert actual is None
                else:
                    assert math.isclose(float(actual), float(expected), abs_tol=1e-12)


def test_matrix_status_palette_and_lazy_rendering_contract() -> None:
    expected = {
        "Виконано": "#118847",
        "Частково виконано": "#F4B400",
        "Не виконано": "#DC4A4A",
        "Не подано": "#B42318",
        "Не настав час": "#8A96A8",
        "Втратило актуальність": "#5B21B6",
        "Не визначено": "#61708A",
    }
    assert {key: status_color(key) for key in expected} == expected

    page = (ROOT / "pages/2_Дашборди_тест.py").read_text(encoding="utf-8")
    assert 'st.session_state.setdefault("dashboard_test_expanded_goals", [])' in page
    assert 'st.button("Розгорнути все"' in page
    assert 'st.button("Згорнути все"' in page
    assert "code in expanded_codes" in page
    lazy_guard = re.search(r"if not expanded:\n +continue", page)
    assert lazy_guard is not None
    lazy_index = lazy_guard.start()
    snapshot_index = page.index("matrix_snapshot = _build_matrix_snapshot", lazy_index)
    assert snapshot_index > lazy_index
    assert page.index("px.treemap(", snapshot_index) > snapshot_index
    assert page.index("heatmap_payload(", snapshot_index) > snapshot_index
    # Only the portfolio details may use an expander; goal graphs do not.
    matrix_start = page.index("def _render_goal_achievement_matrices")
    matrix_end = page.index("if not presentation_mode and active_analytic_mode == MODE_SNAPSHOT", matrix_start)
    assert "st.expander(" not in page[matrix_start:matrix_end]


def test_global_status_filter_does_not_narrow_matrix_snapshot() -> None:
    """Regression for the release-blocking status-cohort plumbing bug."""
    page_path = ROOT / "pages/2_Дашборди_тест.py"
    tree = ast.parse(page_path.read_text(encoding="utf-8"))
    fn = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "_build_matrix_snapshot"
    )
    module = ast.Module(body=[fn], type_ignores=[])
    ast.fix_missing_locations(module)

    full_snapshot = pd.DataFrame([
        _snapshot_row("m1", ssp=20, goal="1", task="1.1", status="Виконано", execution=100.0),
        _snapshot_row("m2", ssp=20, goal="1", task="1.1", status="Частково виконано", execution=50.0),
        _snapshot_row("m3", ssp=21, goal="1", task="1.1", status="Не виконано", execution=0.0),
        _snapshot_row("m4", ssp=21, goal="1", task="1.2", status="Не настав час", execution=None),
    ])
    captured = {}

    def fake_build_period_results(strat_df, requests_df, pairs, **kwargs):
        captured["stable_statuses"] = kwargs.get("stable_statuses")
        return {(2026, "III"): {"snapshot": full_snapshot.copy()}}

    fake_breakdowns = SimpleNamespace(
        build_period_results=fake_build_period_results,
        filter_results_by_ssp=lambda results, selected: results,
    )
    namespace = {
        "pd": pd,
        "dashboard_breakdowns_v2": fake_breakdowns,
        "now_kyiv": lambda: pd.Timestamp("2026-12-08"),
        "_dashboard_structural_base": lambda: pd.DataFrame([_measure(1)]),
        "requests_df": pd.DataFrame(),
        "_build_period_source_overrides": lambda pairs, ssp_filter=None: {},
        "selected_department_indices": [],
        # Deliberately active globally: the matrix helper must not use it.
        "selected_statuses": ["Виконано"],
        "quarter_to_roman": lambda value: str(value),
        "core_period_number": lambda year, quarter: int(year) * 10 + {"I": 1, "II": 2, "III": 3, "IV": 4}[quarter],
    }
    exec(compile(module, str(page_path), "exec"), namespace)
    matrix_snapshot = namespace["_build_matrix_snapshot"]([(2026, "III")])

    assert captured["stable_statuses"] is None
    assert set(matrix_snapshot["status_display"]) == {
        "Виконано", "Частково виконано", "Не виконано", "Не настав час"
    }
    assert len(matrix_snapshot) == 4

    page = page_path.read_text(encoding="utf-8")
    assert "_render_goal_achievement_matrices(snapshot_pairs)" in page
    assert "_render_goal_achievement_matrices(active)" not in page


def test_portfolio_is_structural_not_status_bound() -> None:
    source = (ROOT / "core/dashboard_portfolio.py").read_text(encoding="utf-8")
    assert "statuses=" not in source
    assert "Status is deliberately absent" in source


def test_navigation_integrity_and_interactive_contract() -> None:
    """Drill-down retains the filtered unique-measure population and overlaps."""
    first, second = CANONICAL_NPA_DOCUMENTS[:2]
    data = pd.DataFrame([
        _measure(1, ssp=20, goal="1", task="1.1", source_global=first),
        _measure(2, ssp=20, goal="1", task="1.2", source_global=f"{first}; {second}"),
        _measure(3, ssp=21, goal="2", task="2.1", source_national=second),
        _measure(3, ssp=21, goal="2", task="2.1", source_national=second),
    ])
    summary = build_portfolio_summary(data)
    nav = build_portfolio_navigation(data)
    assert summary["measure_count"] == 3
    assert len(nav["goals"]) == summary["goal_count"] == 2
    assert len(nav["tasks"]) == summary["task_count"] == 3
    assert len(nav["ssps"]) == summary["ssp_count"] == 2
    assert len(nav["documents"]) == summary["npa_count"] == 2
    assert sum(g["measure_count"] for g in nav["goals"]) == 3
    assert sum(t["measure_count"] for t in nav["tasks"]) == 3
    assert sum(s["measure_count"] for s in nav["ssps"]) == 3
    assert all(len(x["measures"]) == x["measure_count"] for key in nav for x in nav[key])
    assert {t["code"] for t in nav["goals"][0]["tasks"]} == {"1.1", "1.2"}
    assert nav["documents"][0]["measure_count"] + nav["documents"][1]["measure_count"] == 4
    # Filtering must still determine the whole navigable population.
    narrowed = structural_portfolio(data, ssp=["21"])
    assert [g["code"] for g in build_portfolio_navigation(narrowed)["goals"]] == ["2"]
    assert all(not values for values in build_portfolio_navigation(pd.DataFrame()).values())


def test_portfolio_fragment_buttons_expand_collapse_and_switch_views() -> None:
    """Exercise every category with a minimal Streamlit stand-in.

    This checks state transitions and keyboard-accessible native button
    registrations without depending on a remote Streamlit/Supabase runtime.
    """
    import importlib.util
    from contextlib import nullcontext

    class FakeStreamlit:
        def __init__(self):
            self.session_state: dict = {}
            self.buttons: dict = {}
            self.markup: list[str] = []
            self.fragment = lambda fn: fn

        def markdown(self, message, **kwargs):
            self.markup.append(message)

        def columns(self, specs, **kwargs):
            size = len(specs) if isinstance(specs, (list, tuple)) else specs
            return [nullcontext() for _ in range(size)]

        def container(self, **kwargs):
            return nullcontext()

        def segmented_control(self, label, options, *, key, default=None, **kwargs):
            return self.session_state.setdefault(key, default)

        def text_input(self, label, *, key, **kwargs):
            return self.session_state.setdefault(key, "")

        def button(self, label, *, key, on_click=None, args=(), **kwargs):
            assert key not in self.buttons, key
            self.buttons[key] = (label, on_click, args)
            return False

        def caption(self, message):
            self.markup.append(message)

        def info(self, message):
            self.markup.append(message)

        def click(self, key):
            label, callback, args = self.buttons[key]
            assert callback is not None, (key, label)
            callback(*args)

    ui_path = ROOT / "core/dashboard_portfolio_ui.py"
    source = ui_path.read_text(encoding="utf-8")
    assert "@st.fragment" in source
    assert "st.rerun(" not in source
    assert "get_supabase_client" not in source
    assert "load_strat_matrix" not in source

    fake = FakeStreamlit()
    module_name = "_test_portfolio_ui_fake_streamlit"
    spec = importlib.util.spec_from_file_location(module_name, ui_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get("streamlit")
    sys.modules["streamlit"] = fake
    try:
        spec.loader.exec_module(module)
    finally:
        if previous is None:
            del sys.modules["streamlit"]
        else:
            sys.modules["streamlit"] = previous

    data = pd.DataFrame([
        _measure(i, ssp=20 + i, goal=str(i), task=f"{i}.1")
        for i in range(1, 9)
    ])
    nav = build_portfolio_navigation(data)

    def render():
        fake.buttons.clear()
        fake.markup.clear()
        module._portfolio_navigator_fragment(nav)

    render()
    assert "dpt_more_goals" in fake.buttons
    goal8 = "dpt_goals_" + module._widget_suffix("|8")
    assert goal8 not in fake.buttons  # The first five are initially visible.
    fake.click("dpt_more_goals")
    render()
    assert goal8 in fake.buttons
    assert fake.buttons["dpt_more_goals"][0] == "Згорнути"
    fake.click(goal8)
    render()
    assert fake.session_state["dpt_selected_goals"] == "|8"
    assert "8 — Goal 8" in " ".join(fake.markup)
    fake.click("dpt_more_goals")
    render()
    assert goal8 not in fake.buttons
    assert fake.session_state["dpt_selected_goals"] == "|1"

    for category, tab in (("ssps", "ССП"), ("tasks", "Завдання"), ("documents", "Документи")):
        fake.session_state["dpt_portfolio_tab"] = tab
        render()
        if category != "documents":
            assert "dpt_more_" + category in fake.buttons
            fake.click("dpt_more_" + category)
            render()
            assert fake.buttons["dpt_more_" + category][0] == "Згорнути"

    fake.session_state["dpt_portfolio_tab"] = "Інше"
    for label in ("Заступники", "Типи продуктів", "Фінансування", "КПКВК"):
        fake.session_state["dpt_extra_tab"] = label
        render()
    assert "st.button" not in " ".join(fake.markup)


def run() -> None:
    tests = [name for name, value in globals().items() if name.startswith("test_") and callable(value)]
    for name in sorted(tests):
        globals()[name]()
        print(f"PASS {name}")
    print(f"PASS {len(tests)} dashboard-test regression checks")


if __name__ == "__main__":
    run()
