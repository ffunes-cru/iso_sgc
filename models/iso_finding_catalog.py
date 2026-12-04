from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

# Options the code itself uses (findings raised by audits, special releases and change requests).
# They can be renamed or archived, but not deleted.
SYSTEM_XMLIDS = {
    "iso_sgc.finding_origin_internal_audit",
    "iso_sgc.finding_origin_quality_wall",
    "iso_sgc.finding_origin_change_management",
    "iso_sgc.finding_type_improvement",
    "iso_sgc.finding_type_minor_nc",
    "iso_sgc.finding_type_major_nc",
    "iso_sgc.finding_type_nonconforming_product",
    "iso_sgc.finding_type_procedure",
    "iso_sgc.finding_process_improvement",
    "iso_sgc.finding_process_other",
}


class IsoCatalogMixin(models.AbstractModel):
    """A list of options for a dropdown of the finding (origin, type, process).

    Only ISO administrators create or edit options. An option without a company is offered in every
    company; with a company, only there.
    """

    _name = "iso.catalog.mixin"
    _description = "ISO finding dropdown option"
    _order = "sequence, name, id"

    # Name of the `iso.finding` field that points to this model (set by each concrete model).
    _finding_field = None

    name = fields.Char(required=True, help="Text shown in the dropdown.")
    sequence = fields.Integer(default=10, help="Order in the dropdown: lower numbers come first.")
    active = fields.Boolean(
        default=True, help="Archive an option to stop offering it; the findings that already use it keep it.",
    )
    company_id = fields.Many2one(
        "res.company", "Company", index=True, help="Leave empty to offer this option in every company.",
    )
    finding_count = fields.Integer(
        "Findings", compute="_compute_finding_count", help="Number of findings that use this option.",
    )

    def _compute_finding_count(self):
        counts = dict(
            self.env["iso.finding"].sudo()._read_group(
                [(self._finding_field, "in", self.ids)], [self._finding_field], ["__count"],
            ),
        )
        for rec in self:
            rec.finding_count = counts.get(rec, 0)

    @api.constrains("name", "company_id", "active")
    def _check_unique_name(self):
        """The same text cannot be offered twice in a company (an option without company counts in all)."""
        for rec in self.filtered("active"):
            domain = [("id", "!=", rec.id), ("name", "=", rec.name)]
            if rec.company_id:
                domain.append(("company_id", "in", [False, rec.company_id.id]))
            if self.sudo().search_count(domain, limit=1):
                raise ValidationError(self.env._('The option "%s" already exists.', rec.name))

    @api.ondelete(at_uninstall=False)
    def _unlink_except_system(self):
        """Options used by the module's own code cannot be deleted, only renamed or archived."""
        for rec, xmlid in self.get_external_id().items():
            if xmlid in SYSTEM_XMLIDS:
                raise UserError(
                    self.env._(
                        'The option "%s" is used by the system and cannot be deleted. Archive it instead.',
                        self.browse(rec).name,
                    ),
                )


class IsoFindingOrigin(models.Model):
    """Where a finding comes from (internal audit, customer complaint…)."""

    _name = "iso.finding.origin"
    _inherit = ["iso.catalog.mixin"]
    _description = "ISO finding origin"
    _finding_field = "origin_id"


class IsoFindingType(models.Model):
    """What kind of finding it is (minor nonconformity, nonconforming product…)."""

    _name = "iso.finding.type"
    _inherit = ["iso.catalog.mixin"]
    _description = "ISO finding type"
    _finding_field = "type_id"


class IsoFindingProcess(models.Model):
    """The process (sector) that generates the deviation. Not the audited processes of the planning."""

    _name = "iso.finding.process"
    _inherit = ["iso.catalog.mixin"]
    _description = "ISO finding process"
    _finding_field = "process_id"
