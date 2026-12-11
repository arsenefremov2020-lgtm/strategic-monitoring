"""File formats for a single export selection on the annual MіO page."""
import csv
from io import BytesIO, StringIO
from zipfile import ZIP_DEFLATED, ZipFile

from core.mio_export_tables import annual_table, display
from core.mio_infographics import INFOGRAPHICS

FORMATS = ("CSV", "Excel", "DOCX", "PDF")


def build_csv(tables, year):
    files = {}
    for name, frame in tables.items():
        if name in INFOGRAPHICS:
            data = frame.to_csv(index=False, sep=";")
        else:
            table = annual_table(name, frame, year)
            output = StringIO(newline="")
            writer = csv.writer(output, delimiter=";")
            writer.writerow(" / ".join(heading.strip().replace("\n", " ") for heading in column.headers)
                            for column in table.columns)
            writer.writerows([display(value, column.unit) for value, column in zip(row, table.columns)]
                             for row in table.rows)
            data = output.getvalue()
        filename = name.replace("/", " і ")
        files[f"{filename}_{year}.csv"] = data.encode("utf-8-sig")
    if len(files) == 1:
        (name, data), = files.items()
        return data, name, "text/csv"
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return output.getvalue(), f"МіО_{year}_CSV.zip", "application/zip"


def build_excel(tables, context, *, year=None, infographics=None):
    from core.mio_excel import build_infographic_workbook

    return build_infographic_workbook(tables, infographics, context,
                                      infographics.year if year is None else year)


def build_format(format_name, tables, year, context, *, infographics=None):
    if format_name == "CSV":
        return build_csv(tables, year)
    if format_name == "Excel":
        return (build_excel(tables, context, year=year, infographics=infographics), f"МіО_{year}.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    if format_name == "DOCX":
        from core.mio_print import build_docx

        return (build_docx(tables, context, year, infographics), f"МіО_{year}.docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    if format_name == "PDF":
        from core.mio_print import build_pdf

        return build_pdf(tables, context, year, infographics), f"МіО_{year}.pdf", "application/pdf"
    raise ValueError(format_name)
