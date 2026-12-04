from odoo import SUPERUSER_ID, api

from odoo.addons.iso_sgc.tools.catalog_migration import migrate_free_text


def migrate(cr, version):
    """Origin, type and process of the findings stop being free text (see `tools/catalog_migration.py`).

    `origin_id` is still empty while the module updates, so it is made required here, once it is filled.
    """
    if not version:
        return
    migrate_free_text(api.Environment(cr, SUPERUSER_ID, {}))
    cr.execute("SELECT 1 FROM iso_finding WHERE origin_id IS NULL LIMIT 1")
    if not cr.fetchone():
        cr.execute("ALTER TABLE iso_finding ALTER COLUMN origin_id SET NOT NULL")
