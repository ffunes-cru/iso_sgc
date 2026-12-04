from odoo import SUPERUSER_ID, api

from odoo.addons.iso_sgc.tools.clause_migration import migrate_clause_text


def migrate(cr, version):
    """The clauses of the audit processes stop being text (see `tools/clause_migration.py`)."""
    if version:
        migrate_clause_text(api.Environment(cr, SUPERUSER_ID, {}))
