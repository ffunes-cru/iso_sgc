"""Turns the free-text origin, type and process of findings into dropdown options (19.0.1.1.0).

Every distinct text becomes an option, exactly as it was written: nothing is merged, so two spellings of the
same thing stay as two options for an administrator to review (Configuration shows how many findings use each).
"""
import logging

from psycopg2 import sql

_logger = logging.getLogger(__name__)

# table, old text column, new many2one column, model of the options
LEGACY_COLUMNS = [
    ("iso_finding", "origin", "origin_id", "iso.finding.origin"),
    ("iso_finding", "type", "type_id", "iso.finding.type"),
    ("iso_finding", "process", "process_id", "iso.finding.process"),
    ("iso_audit_line", "process", "process_id", "iso.finding.process"),
]


def _column_exists(cr, table, column):
    cr.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_name = %s AND column_name = %s", (table, column),
    )
    return bool(cr.fetchone())


def migrate_free_text(env):
    """Link every row to the option named like its old text, creating the options that do not exist yet.

    The old column is dropped once all its texts are linked. Returns the names of the options it created,
    by model, so the caller can report them.
    """
    cr = env.cr
    created = {}
    for table, old, new, model in LEGACY_COLUMNS:
        if not _column_exists(cr, table, old):
            continue
        names = {"table": sql.Identifier(table), "old": sql.Identifier(old), "new": sql.Identifier(new)}
        cr.execute(
            sql.SQL(
                "SELECT DISTINCT btrim({old}) FROM {table} WHERE {new} IS NULL AND btrim(coalesce({old}, '')) <> ''",  # noqa: RUF027
            ).format(**names),
        )
        options = env[model].with_context(active_test=False)
        for (text,) in cr.fetchall():
            option = options.search([("name", "=", text), ("company_id", "=", False)], limit=1)
            if not option:
                option = options.create({"name": text})
                created.setdefault(model, []).append(text)
            cr.execute(
                sql.SQL(
                    "UPDATE {table} SET {new} = %s WHERE {new} IS NULL AND btrim({old}) = %s",  # noqa: RUF027
                ).format(**names),
                (option.id, text),
            )
        cr.execute(sql.SQL("ALTER TABLE {table} DROP COLUMN {old}").format(**names))  # noqa: RUF027
    env.invalidate_all()
    for model, texts in created.items():
        _logger.warning(
            "%s: %s option(s) created from free text, to review in Configuration: %s",
            model, len(texts), ", ".join(sorted(texts)),
        )
    return created
