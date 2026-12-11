"""Annual projections of the approved Google Sheets MіO headers."""
from dataclasses import dataclass
from numbers import Real

import pandas as pd


@dataclass(frozen=True)
class Column:
    key: str
    headers: tuple[str, ...]
    width: float
    unit: str = ""


@dataclass(frozen=True)
class Table:
    columns: tuple[Column, ...]
    rows: tuple[tuple, ...]

    @property
    def header_count(self):
        return max(len(column.headers) for column in self.columns)

    def header_cells(self):
        """Yield inclusive rectangles for a hierarchy of column headers."""
        count = self.header_count
        for depth in range(count):
            start = 0
            while start < len(self.columns):
                path = self.columns[start].headers
                if depth >= len(path):
                    start += 1
                    continue
                end = start + 1
                while end < len(self.columns):
                    other = self.columns[end].headers
                    if other[:depth + 1] != path[:depth + 1] or (len(path) == depth + 1) != (len(other) == depth + 1):
                        break
                    end += 1
                yield depth, count - 1 if depth == len(path) - 1 else depth, start, end - 1, path[depth]
                start = end


PERIODS = ("І квартал", "І півріччя", "9 місяців", "РІК")
SOURCE_HIERARCHY = "Стратегічні ЦІЛІ / Завдання / Заходи"
SOURCE_INDICATORS = "ІНДИКАТОРИ "
SOURCE_MEASURES = "Заходи"
SOURCE_UNITS = "Одиниці виміру"
SOURCE_TARGET = "Цільові орієнтири на кінець 2028 року"
SOURCE_PROGRESS = "Оцінка прогресу у досягненні, %"
SOURCE_CHANGE = "Зміна до попереднього року, %"
SOURCE_COST = "К еластичності"


def c(key, label, width, unit=""):
    return Column(key, (label,) if isinstance(label, str) else tuple(label), width, unit)


def _owner_columns(label, name="Власник"):
    return [c("__level", label, 51), c("Код", label, 31), c(name, label, 166)]


def _measure_columns():
    return [
        c("Стратегічна ціль", "Стратегічна ціль", 90),
        c("Завдання", "Завдання", 100),
        c("Захід", SOURCE_MEASURES, 35),
        c("Назва заходу", SOURCE_MEASURES, 151),
    ]


def _source_level(level, code):
    return f"СЦ {code.rstrip('.')}" if level == "goal" else f"Завдання {code}"


def _repeated_labels(frame, columns, reset_on=()):
    # The source sheet prints the hierarchy label at the start of each run.
    original = frame.copy()
    for column in columns:
        same = original[column].eq(original[column].shift())
        for parent in reset_on:
            same &= original[parent].eq(original[parent].shift())
        frame[column] = frame[column].mask(same, "")


def _rows(frame, columns):
    return Table(tuple(columns), tuple(frame.reindex(columns=[column.key for column in columns])
                                      .itertuples(index=False, name=None)))


def annual_table(name, frame, year):
    y = str(year)
    frame = frame.copy()
    if name == "М_заходи":
        columns = _measure_columns() + [c("Індикатор", SOURCE_INDICATORS, 135), c("Од. виміру", SOURCE_UNITS, 50)]
        for suffix, period in zip(("I кв", "I пів", "9 міс", "РІК"), PERIODS):
            columns += [c(f"Факт · {suffix}", (y, period, "Факт"), 40),
                        c(f"Стан · {suffix}", (y, period, "Стан виконання"), 64)]
        columns += [c("План (ціль. орієнтир)", "План (цільовий орієнтир)" + ("\n" if year < 2028 else ""), 65),
                    c("Факт/План, %", "Співвідношення Факту і Плану, %", 87)]
    elif name in {"РВ (Заходи)", "РВ (СЦ, Завдання)"}:
        by_measure = name == "РВ (Заходи)"
        columns = (_measure_columns() + [c("Індикатор", "Індикатори", 230)] if by_measure
                   else _owner_columns(SOURCE_HIERARCHY, "Назва"))
        columns += [c(f"Бал · {suffix}", (y, label), 62, "ratio") for suffix, label in
                    zip(("I кв", "I пів", "9 міс", "РІК"), (*PERIODS[:3], "рік"))]
        columns += [c("Кінцевий результат", "Кінцевий результат", 98)]
        if not by_measure:
            frame["__level"] = [_source_level(row["Тип"], row["Код"]) for row in frame.to_dict("records")]
    elif name in {"МіО цілі/завдання", "Інт_Оцінка"}:
        integrated = name == "Інт_Оцінка"
        columns = _owner_columns("СТРАТЕГІЧНІ ЦІЛІ ТА ЗАВДАННЯ" if integrated else SOURCE_HIERARCHY)
        columns += [c("Індикатор", "Індикатори" if integrated else SOURCE_INDICATORS, 207),
                    c("Од. виміру", SOURCE_UNITS, 57)]
        if integrated:
            columns += [
                c(f"fact_{year}", (y, "Факт"), 52),
                c(f"h_{year}", (y, "Зведена оцінка прогресу у досягненні"), 101, "percent"),
                c(f"i_{year}", (y, "Зведена оцінка виконання заходів", "20%"), 95, "percent"),
                c(f"j_{year}", (y, "Зведена оцінка виконання завдань по індикаторам", "30%"), 104, "percent"),
                c(f"k_{year}", (y, "Зведена оцінка прогресу у досягненні по індикаторам Цілей", "50%"), 112, "percent"),
                c(f"int_{year}", (y, "ІНТЕГРАЛЬНА ОЦІНКА"), 81, "percent"),
            ]
        else:
            columns += [c(f"Факт {yr}", (str(yr), "Факт"), 49) for yr in (2021, 2024, 2025)]
            columns += [c(f"Факт {year}", (y, "Факт"), 50),
                        c(f"Зміна {year}", (y, SOURCE_CHANGE), 78)]
            if year == 2028:
                columns += [c("Факт/ціль 2028, %", (y, "Співвідношення Факту і цільового орієнтиру, %"), 99),
                            c("Відхилення 2028", (y, "Відхилення Факту і цільового орієнтиру"), 88)]
            columns += [c("__symbol", (y, SOURCE_PROGRESS), 29, "symbol"),
                        c(f"Оцінка {year}", (y, SOURCE_PROGRESS), 70)]
            columns.insert(-4 if year == 2029 else len(columns), c("Ціль 2028", SOURCE_TARGET, 81))
            frame["__symbol"] = [progress_symbol(row.get(f"Оцінка {year}")) for row in frame.to_dict("records")]
        frame["__level"] = [_source_level(row["Рівень"], row["Код"]) for row in frame.to_dict("records")]
        if not frame.empty:
            _repeated_labels(frame, ("__level", "Власник"), ("Код",))
    elif name == "МіО Фінансування":
        from core.mio_shared import OTHER_ELASTICITY, OTHER_FACT, OTHER_NOTE, OTHER_PCT, OTHER_PLAN

        label = "Стратегічні цілі, завдання та заходи до них"
        budget, other = "Державний бюджет України", "МТД та інші джерела фінансування"
        columns = [
            c("Захід", label, 45), c("Назва заходу", label, 220),
            c("КПКВК", (budget, "КПКВК"), 66),
        ]
        for group, keys, note in (
            (budget, ("План, млрд грн", "Факт, млрд грн", "% виконання",
                      "Стан виконання заходу, %", "Коефіцієнт еластичності"), "Держбюджет · Примітка до плану"),
            (other, (OTHER_PLAN, OTHER_FACT, OTHER_PCT, "Стан виконання заходу, %", OTHER_ELASTICITY), OTHER_NOTE),
        ):
            if group == other:
                columns.append(c("Інше джерело фінансування", (other, "Джерело фінансування"), 88))
            sep = " \n" if group == budget else "\n"
            headings = (f"план{sep}(млрд грн)", f"факт{sep}(млрд грн)", "% виконання",
                        "стан виконання заходу, %", f"{SOURCE_COST}{sep}(% виконання/стан виконання заходу)")
            for index, (key, heading) in enumerate(zip(keys, headings)):
                if index == 0:
                    planned = frame.get(key, pd.Series(index=frame.index, dtype=object))
                    notes = frame.get(note, pd.Series(index=frame.index, dtype=object))
                    frame[key] = planned.astype(object).where(planned.notna(), notes)
                columns.append(c(key, (group, y, heading), (61, 58, 55, 72, 78)[index],
                                 "percent" if index in (2, 3) else ""))
    else:
        raise ValueError(name)

    if "Заходи" in [column.headers[0] for column in columns] and not frame.empty:
        frame["Стратегічна ціль"] = frame["Стратегічна ціль"].str.replace(r"^(\d+\.)", r"СЦ\1", regex=True)
        frame["Завдання"] = frame["Завдання"].str.replace(r"^\d+(?:\.\d+)+\.\s+", "", regex=True)
        _repeated_labels(frame, ("Стратегічна ціль", "Завдання"), ("Стратегічна ціль",))
    return _rows(frame, columns)


SYMBOLS = {"🟢": "#42895C", "🟡": "#B08006", "🔴": "#BD525C", "⚫": "#27323F"}


def progress_symbol(value):
    if isinstance(value, Real) and not pd.isna(value):
        return "🟢" if value >= 90 else "🟡" if value >= 50 else "🔴" if value >= 20 else "⚫"
    return ""


def display(value, unit=""):
    if pd.isna(value):
        return ""
    if unit in ("ratio", "percent") and isinstance(value, Real):
        percentage = value * 100 if unit == "ratio" else value
        return f"{percentage:.1f}".replace(".", ",") + "%"
    if isinstance(value, float):
        return f"{value:.9f}".rstrip("0").rstrip(".").replace(".", ",")
    return str(value)
