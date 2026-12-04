"""Turns the clauses each audit process had typed as text into shared clause records (19.0.1.6.0)."""
import logging

_logger = logging.getLogger(__name__)


def migrate_clause_text(env):
    """Link every process to the clauses its old text listed, one per line, and drop the text column.

    A clause is matched by its exact text, so the ones the module installs are reused and the ones an
    administrator typed are created. An indented line is a part of the previous line that is not indented.
    Returns the names of the clauses it created.
    """
    cr = env.cr
    cr.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_name = 'iso_audit_process' AND column_name = 'clauses'",
    )
    if not cr.fetchone():
        return []
    Clause = env["iso.audit.clause"].with_context(active_test=False)
    created = []
    cr.execute("SELECT id, clauses FROM iso_audit_process WHERE coalesce(clauses, '') <> '' ORDER BY sequence, id")
    for process_id, text in cr.fetchall():
        process = env["iso.audit.process"].browse(process_id)
        parent = Clause
        for line in text.splitlines():
            name = line.strip()
            if not name:
                continue
            clause = Clause.search([("name", "=", name)], limit=1)
            if not clause:
                is_part = line[:1].isspace() and parent
                clause = Clause.create({"name": name, "parent_id": parent.id if is_part else False, "sequence": 1000})
                created.append(name)
            if not line[:1].isspace():
                parent = clause
            process.clause_ids = [(4, clause.id)]
    cr.execute("ALTER TABLE iso_audit_process DROP COLUMN clauses")
    if created:
        _logger.warning("iso.audit.clause: %s clause(s) created from the text of the processes: %s",
                        len(created), "; ".join(created))
    return created
