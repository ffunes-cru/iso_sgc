from odoo import api, fields, models
from odoo.exceptions import ValidationError


class IsoAuditProcess(models.Model):
    """One of the processes audited every quarter (12 by default; data, editable by admins)."""

    _name = "iso.audit.process"
    _description = "ISO audit process"
    _order = "sequence, id"

    name = fields.Char(required=True, translate=False, help="Name of the process that is audited every quarter.")
    sequence = fields.Integer(default=10, help="Order in the lists: lower numbers come first.")
    active = fields.Boolean(default=True, help="Archive a process to leave it out of the next plannings.")
    objective = fields.Text(help="What the process is for; the auditor sees it on the audit.")
    clause_ids = fields.Many2many(
        "iso.audit.clause", "iso_audit_process_clause_rel", "process_id", "clause_id", "Clauses",
        help="Clauses of the standard that this process has to meet. They are edited once, in Configuration.",
    )
    deliverable_ids = fields.One2many(
        "iso.audit.process.deliverable", "process_id", "Deliverables",
        help="What the auditor checks in this process and the evidence that supports it.",
    )


class IsoAuditClause(models.Model):
    """A clause of the standard (e.g. "7.5.1 Generalidades"). Written once and picked by the processes it applies to."""

    _name = "iso.audit.clause"
    _description = "ISO audit clause"
    _order = "sequence, id"

    name = fields.Char("Clause", required=True, help="Number and title of the clause, as cited in the audit reports.")
    sequence = fields.Integer(default=10, help="Order in the lists: lower numbers come first.")
    parent_id = fields.Many2one(
        "iso.audit.clause", "Part of", ondelete="restrict", index=True,
        help="Clause this one is a part of (for sub-clauses).",
    )
    active = fields.Boolean(default=True, help="Archive a clause to stop offering it to the processes.")
    process_ids = fields.Many2many(
        "iso.audit.process", "iso_audit_process_clause_rel", "clause_id", "process_id", "Processes",
        help="Audit processes that have to meet this clause.",
    )

    _name_unique = models.Constraint("unique(name)", "This clause already exists.")

    @api.constrains("parent_id")
    def _check_parent(self):
        if self._has_cycle():
            raise ValidationError(self.env._("A clause cannot be a part of itself."))


class IsoAuditProcessDeliverable(models.Model):
    """What the auditor checks in a process and the evidence that supports it."""
    _name = "iso.audit.process.deliverable"
    _description = "ISO audit process deliverable"
    _order = "sequence, id"

    process_id = fields.Many2one(
        "iso.audit.process", required=True, ondelete="cascade",
        help="Audit process this deliverable belongs to.",
    )
    sequence = fields.Integer(default=10, help="Order in the list: lower numbers come first.")
    name = fields.Char("Title", required=True, help="Short name of what is checked.")
    description = fields.Text(help="What the auditor has to verify.")
    evidence = fields.Text(help="One piece of evidence per line.")


class IsoActivityTemplate(models.Model):
    """Routine SGC activity offered by default when creating a calendar (e.g. yearly supplier evaluation)."""

    _name = "iso.activity.template"
    _description = "ISO routine activity template"
    _order = "sequence, id"

    name = fields.Char(
        required=True,
        help="Name of the routine activity, as it will appear in the tasks of the planning.",
    )
    sequence = fields.Integer(default=10, help="Order in the list: lower numbers come first.")
    active = fields.Boolean(default=True, help="Archive an activity to stop offering it when a planning is created.")
    frequency = fields.Selection(
        [("annual", "Annual"), ("semester", "Semester"), ("quarterly", "Quarterly"), ("monthly", "Monthly")],
        required=True,
        default="annual",
        help="How often it is done in the year: it decides how many tasks the planning gets.",
    )


class ResCompany(models.Model):
    """Adds the default scope text used by the company's internal-audit reports."""
    _inherit = "res.company"

    iso_audit_scope = fields.Text(
        "ISO audit scope", help="Default scope text of the internal audit reports of this company.",
    )
