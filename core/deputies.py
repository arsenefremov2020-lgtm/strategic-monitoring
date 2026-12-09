"""Resolve Deputy Ministers from the strategic workbook’s SSP distribution."""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Iterable

from core.excel_loader import read_excel_sheet
from core.text_utils import raw_value

DEPUTY_MINISTER_BY_SSP: dict[str, str] = {
    "20": "ПИВОВАРОВ Андрій Андрійович",
    "21": "ПИВОВАРОВ Андрій Андрійович",
    "22": "ПИВОВАРОВ Андрій Андрійович",
    "23": "ЦИБОРТ Олександр Сергійович",
    "24": "ПИВОВАРОВ Андрій Андрійович",
    "25": "СОБОЛЕВ Олексій Дмитрович",
    "26": "БЕЗКАРАВАЙНИЙ Ігор Володимирович",
    "27": "КІНДРАТІВ Віталій Зіновійович",
    "28": "АРТЕМЕНКО Анна Ігорівна",
    "29": "КІНДРАТІВ Віталій Зіновійович",
    "30": "МАРЧАК Дарія Миколаївна",
    "31": "ПЕРЕЛИГІН Єгор Євгенович",
    "32": "МАРЧАК Дарія Миколаївна",
    "33": "АРТЕМЕНКО Анна Ігорівна",
    "34": "ПЕТРУК Віталій Вікторович",
    "35": "АРТЕМЕНКО Анна Ігорівна",
    "36": "ЦИБОРТ Олександр Сергійович",
    "37": "МАРЧАК Дарія Миколаївна",
    "38": "КІНДРАТІВ Віталій Зіновійович",
    "39": "ПЕРЕЛИГІН Єгор Євгенович",
    "40": "ЦИБОРТ Олександр Сергійович",
    "41": "ПЕТРУК Віталій Вікторович",
    "42": "АРТЕМЕНКО Анна Ігорівна",
    "43": "МАРЧАК Дарія Миколаївна",
    "44": "КІНДРАТІВ Віталій Зіновійович",
    "45": "ПИВОВАРОВ Андрій Андрійович",
    "46": "КІНДРАТІВ Віталій Зіновійович",
    "47": "МАРЧАК Дарія Миколаївна",
    "48": "МАРЧАК Дарія Миколаївна",
    "49": "АРТЕМЕНКО Анна Ігорівна",
    "50": "СОБОЛЕВ Олексій Дмитрович",
    "51": "ПИВОВАРОВ Андрій Андрійович",
    "52": "БЕЗКАРАВАЙНИЙ Ігор Володимирович",
    "54": "ПИВОВАРОВ Андрій Андрійович",
    "55": "ПИВОВАРОВ Андрій Андрійович",
    "56": "КРАСНОЛУЦЬКИЙ Олександр Васильович",
    "57": "ПИВОВАРОВ Андрій Андрійович",
    "58": "ПИВОВАРОВ Андрій Андрійович",
    "59": "СОБОЛЕВ Олексій Дмитрович",
    "60": "КРАСНОЛУЦЬКИЙ Олександр Васильович",
    "61": "КІНДРАТІВ Віталій Зіновійович",
    "62": "ПЕРЕЛИГІН Єгор Євгенович",
    "63": "КРАСНОЛУЦЬКИЙ Олександр Васильович",
    "64": "КРАСНОЛУЦЬКИЙ Олександр Васильович",
    "65": "КРАСНОЛУЦЬКИЙ Олександр Васильович",
    "67": "КРАСНОЛУЦЬКИЙ Олександр Васильович",
    "68": "КРАСНОЛУЦЬКИЙ Олександр Васильович",
    "69": "ВИСОЦЬКИЙ Тарас Миколайович",
    "70": "ВИСОЦЬКИЙ Тарас Миколайович",
    "71": "БАШЛИК Денис Олександрович",
    "72": "ВИСОЦЬКИЙ Тарас Миколайович",
    "73": "БАШЛИК Денис Олександрович",
    "74": "ОВЧАРЕНКО Ірина Іванівна",
    "75": "ПИВОВАРОВ Андрій Андрійович",
    "76": "ПИВОВАРОВ Андрій Андрійович",
    "77": "МАРЧАК Дарія Миколаївна",
    "78": "",
    "79": "",
    "80": "ВИСОЦЬКИЙ Тарас Миколайович",
}


def split_department_indices(value: object) -> list[str]:
    """Extract all two-digit SSP indices from a mixed department field."""
    if value is None:
        return []
    return list(dict.fromkeys(re.findall(r"\b\d{1,2}\b", raw_value(value))))


@lru_cache(maxsize=1)
def _load_deputies_by_ssp() -> dict[str, str] | None:
    """Read the distribution sheet even when it is hidden in Excel."""
    try:
        source = read_excel_sheet(sheet_name="Розподіл - ЗММіністр")
    except (ValueError, FileNotFoundError):
        # Older workbooks and offline callers predate the distribution sheet.
        return None

    mapping = {}
    for department, deputy in source.iloc[:, :2].itertuples(index=False, name=None):
        indices = split_department_indices(department)
        if indices:
            mapping[indices[0]] = raw_value(deputy)
    if not mapping:
        raise ValueError("Вкладка «Розподіл - ЗММіністр» не містить розподілу за ССП.")
    return mapping


def get_deputies_by_ssp() -> dict[str, str]:
    return _load_deputies_by_ssp() or DEPUTY_MINISTER_BY_SSP


def clear_deputies_cache() -> None:
    _load_deputies_by_ssp.cache_clear()


def get_deputy_for_ssp(ssp_index: object) -> str:
    """Return the Deputy Minister for a single SSP index."""
    return get_deputies_by_ssp().get(str(ssp_index).strip(), "")


def get_deputy_minister_by_main_ssp(value: object) -> str:
    """Return distinct deputies for every main executor in the field."""
    names = (
        name.strip() for index in split_department_indices(value)
        for name in get_deputy_for_ssp(index).split("/") if name.strip()
    )
    return " / ".join(dict.fromkeys(names))


def add_deputy_by_ssp_column(df, department_col: str = "department", output_col: str = "deputy_minister_by_ssp"):
    """Add a Deputy Minister column based on the main SSP index."""
    data = df.copy()
    if data.empty:
        data[output_col] = ""
        return data
    data[output_col] = data[department_col].apply(get_deputy_minister_by_main_ssp) if department_col in data.columns else ""
    data[output_col] = data[output_col].replace("", "Не визначено")
    return data


UNASSIGNED_DEPUTY = "Заступника не визначено"


def deputy_names(value: object) -> set[str]:
    """Return individual assignees from a cell that may contain joint supervision."""
    return {name.strip() for name in raw_value(value).split("/") if name.strip()}


def deputy_options(values: Iterable[object]) -> list[str]:
    """Show each deputy separately and retain the option for unassigned measures."""
    options = set()
    for value in values:
        options.update(deputy_names(value) or {UNASSIGNED_DEPUTY})
    return sorted(options)


def matches_deputies(value: object, selected: Iterable[object]) -> bool:
    assigned = deputy_names(value) or {UNASSIGNED_DEPUTY}
    return any(assigned & deputy_names(option) for option in selected)


def unique_deputies(indices: Iterable[object]) -> list[str]:
    """Return sorted unique Deputy Ministers for a collection of SSP indices."""
    return sorted({name for index in indices for name in deputy_names(get_deputy_for_ssp(index))})
