from odoo import fields, models

from odoo.addons.iso_sgc.tools import guide


class IsoGuideWizard(models.TransientModel):
    """Prints the user guide of one role (PDF). The text comes from `docs/guia/`, see `tools/guide.py`."""

    _name = "iso.guide.wizard"
    _description = "Print the ISO SGC user guide"

    role = fields.Selection(
        [
            ("owner", "Owner of a finding"),
            ("analyst", "Analysis responsible"),
            ("action", "Responsible of an action"),
            ("reviewer", "Reviewer and approver"),
            ("admin", "ISO administrator"),
        ],
        required=True, default="owner",
        help="The guide explains what the person in this role does. One person may have several roles.",
    )

    def _guide_html(self):
        """The guide of the chosen role, as HTML for the report."""
        self.ensure_one()
        return guide.guide_html(self.role)

    def action_print(self):
        """Print the guide of the chosen role."""
        self.ensure_one()
        return self.env.ref("iso_sgc.action_report_iso_guide").report_action(self)
