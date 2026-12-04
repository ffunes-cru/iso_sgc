"""Reads a spreadsheet of findings and their actions (xlsx or csv) into plain rows. No database access here.

One row is one action; the columns of the finding are repeated on every row of the same finding, which is
identified by its *Referencia*. A row without an action describes a finding that has none yet.
"""
import csv
import io
import unicodedata
from datetime import date, datetime

# Column key -> header shown in the template (Spanish: the people who fill the sheet read it).
COLUMNS = {
    "ref": "Referencia",
    "category": "Categoría",
    "date": "Fecha",
    "company": "Empresa",
    "origin": "Origen",
    "type": "Tipo",
    "process": "Proceso",
    "description": "Descripción",
    "owner": "Dueño (mail)",
    "analyst": "Responsable del análisis (mail)",
    "analysis_deadline": "Fecha límite del análisis",
    "analysis": "Análisis de causa",
    "contingency": "Acciones de contención",
    "action": "Acción",
    "action_user": "Responsable de la acción (mail)",
    "action_deadline": "Fecha límite de la acción",
}
DATE_COLUMNS = ("date", "analysis_deadline", "action_deadline")
CATEGORIES = {"correctivo": "corrective", "mejora": "improvement"}


def normalize(text):
    """Lower case, without accents or repeated spaces: how headers and list values are compared."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    return " ".join("".join(ch for ch in text if not unicodedata.combining(ch)).lower().split())


def parse_date(value):
    """A date cell, `dd/mm/yyyy` or `yyyy-mm-dd`. Returns None for an empty cell; raises ValueError otherwise."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for pattern in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, pattern).date()  # noqa: DTZ007 - a calendar date, no time zone involved
        except ValueError:
            continue
    raise ValueError(text)


def _table(content, filename):
    """The sheet as a list of rows (lists of cell values), whatever the format."""
    if (filename or "").lower().endswith(".csv"):
        text = content.decode("utf-8-sig")
        delimiter = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
        return list(csv.reader(io.StringIO(text), delimiter=delimiter))
    import openpyxl  # noqa: PLC0415 - only needed for xlsx

    sheet = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True).worksheets[0]
    return [list(row) for row in sheet.iter_rows(values_only=True)]


def read_rows(content, filename):
    """Parse the file into `(rows, missing_headers)`.

    Each row is a dict with the keys of COLUMNS plus `number` (the row number in the sheet, as the user sees
    it) and `bad_dates` (headers of the date cells that could not be read). Empty rows are skipped.
    """
    table = _table(content, filename)
    if not table:
        return [], list(COLUMNS.values())
    wanted = {normalize(label): key for key, label in COLUMNS.items()}
    positions = {wanted[normalize(cell)]: index for index, cell in enumerate(table[0]) if normalize(cell) in wanted}
    missing = [COLUMNS[key] for key in ("ref", "origin", "description", "owner") if key not in positions]
    rows = []
    for number, cells in enumerate(table[1:], start=2):
        row = {"number": number, "bad_dates": []}
        for key, label in COLUMNS.items():
            index = positions.get(key)
            value = cells[index] if index is not None and index < len(cells) else None
            if key in DATE_COLUMNS:
                try:
                    row[key] = parse_date(value)
                except ValueError:
                    row[key] = None
                    row["bad_dates"].append(label)
            else:
                row[key] = str(value).strip() if value not in (None, "") else ""
        if any(row[key] for key in COLUMNS):
            rows.append(row)
    return rows, missing


def template_xlsx(lists):
    """The template to download: the columns, an example row and a sheet with the valid values of each list.

    @param lists {"Origen": [...], "Tipo": [...], "Proceso": [...], "Empresa": [...]}
    """
    import xlsxwriter  # noqa: PLC0415

    buffer = io.BytesIO()
    book = xlsxwriter.Workbook(buffer, {"in_memory": True})
    bold = book.add_format({"bold": True, "bg_color": "#DDDDDD"})
    sheet = book.add_worksheet("Hallazgos")
    for column, label in enumerate(COLUMNS.values()):
        sheet.write(0, column, label, bold)
        sheet.set_column(column, column, max(14, len(label) + 2))
    example = {
        "ref": "PLANILLA-001", "category": "Correctivo", "date": "15/03/2026", "company": (lists.get("Empresa") or [""])[0],
        "origin": (lists.get("Origen") or [""])[0], "type": (lists.get("Tipo") or [""])[0],
        "process": (lists.get("Proceso") or [""])[0], "description": "Qué se encontró",
        "owner": "duenio@ejemplo.com", "analyst": "analista@ejemplo.com", "analysis_deadline": "30/03/2026",
        "analysis": "", "contingency": "", "action": "", "action_user": "", "action_deadline": "",
    }
    for column, key in enumerate(COLUMNS):
        sheet.write(1, column, example[key])
    valid = book.add_worksheet("Listas")
    for column, (label, values) in enumerate({"Categoría": ["Correctivo", "Mejora"], **lists}.items()):
        valid.write(0, column, label, bold)
        valid.set_column(column, column, 34)
        for line, value in enumerate(values, start=1):
            valid.write(line, column, value)
    notes = book.add_worksheet("Instrucciones")
    for line, text in enumerate([
        "Una fila por acción. Las columnas del hallazgo se repiten en cada fila del mismo hallazgo.",
        "Referencia identifica al hallazgo en la planilla: las filas con la misma referencia son un solo hallazgo.",
        "Un hallazgo ya importado (misma referencia y empresa) no se vuelve a crear.",
        "Origen, Tipo y Proceso tienen que estar escritos como en la hoja Listas.",
        "Tipo y Proceso son obligatorios en los correctivos. Las mejoras no llevan análisis.",
        "Para cargar acciones de un correctivo hay que completar el Análisis de causa.",
        "Las personas se indican por su mail (o su usuario) de Odoo.",
        "Fechas: 31/12/2026 o 2026-12-31. Borrar la fila de ejemplo antes de importar.",
    ]):
        notes.write(line, 0, text)
    notes.set_column(0, 0, 110)
    book.close()
    return buffer.getvalue()
