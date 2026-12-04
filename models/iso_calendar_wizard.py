import re

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

from .iso_calendar import FREQUENCIES
from odoo.addons.iso_sgc.tools import calendar_rules

# The four audit quarters, as (label, field suffix): `date_t1` on the wizard, `user_t1` on each process row.
QUARTERS = [(q, q.lower()) for q, _month, _day in calendar_rules.AUDIT_QUARTERS]


class IsoCalendarWizard(models.TransientModel):
    """Generates a yearly planning: every audit process in the 4 quarters + the routine activities.

    Internal audits are planned in a grid of their own: one row per process, one column per quarter.
    """

    _name = "iso.calendar.wizard"
    _description = "Create ISO annual planning"

    year = fields.Integer(
        required=True, default=lambda s: fields.Date.context_today(s).year + 1,
        help="Year to plan.",
    )
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda s: s.env.company,
        help="Company the planning is for.",
    )
    name = fields.Char(required=True, help="Name of the planning; it is proposed from the company and the year.")

    @api.depends("year")
    def _compute_display_name(self):
        for w in self:
            w.display_name = self.env._("Annual planning %s", w.year)

    description = fields.Text(help="Notes about this planning (optional).")
    global_auditor_id = fields.Many2one(
        "res.users", "Apply this auditor to all audits",
        help="Choosing a user here sets them as auditor of every process and quarter.",
    )
    global_responsible_id = fields.Many2one(
        "res.users", "Apply this responsible to all routine activities",
        help="Choosing a user here sets them as responsible of every routine activity.",
    )
    # One date per quarter for every process: a single audit can be rescheduled later, on its task.
    date_t1 = fields.Date(
        "T1 date", compute="_compute_quarter_dates", store=True, precompute=True, readonly=False, required=True,
        help="Deadline of the first-quarter audits of every process.",
    )
    date_t2 = fields.Date(
        "T2 date", compute="_compute_quarter_dates", store=True, precompute=True, readonly=False, required=True,
        help="Deadline of the second-quarter audits of every process.",
    )
    date_t3 = fields.Date(
        "T3 date", compute="_compute_quarter_dates", store=True, precompute=True, readonly=False, required=True,
        help="Deadline of the third-quarter audits of every process.",
    )
    date_t4 = fields.Date(
        "T4 date", compute="_compute_quarter_dates", store=True, precompute=True, readonly=False, required=True,
        help="Deadline of the fourth-quarter audits of every process.",
    )
    audit_line_ids = fields.One2many(
        "iso.calendar.wizard.audit", "wizard_id", "Internal audits",
        help="One row per process, with the auditor of each quarter.",
    )
    activity_line_ids = fields.One2many(
        "iso.calendar.wizard.activity", "wizard_id", "Routine activities",
        help="Routine activities of the year, with their frequency and responsible.",
    )

    @api.model
    def default_get(self, fields_list):
        """Prefill the 12 processes x 4 quarters and the routine-activity templates."""
        res = super().default_get(fields_list)
        year = res.get("year") or fields.Date.context_today(self).year + 1
        company = self.env["res.company"].browse(res.get("company_id") or self.env.company.id)
        res.setdefault("name", self.env._("ISO planning %s %s", company.name, year))
        res["audit_line_ids"] = [(0, 0, {"process_id": p.id}) for p in self.env["iso.audit.process"].search([])]
        res["activity_line_ids"] = [
            (0, 0, {"name": t.name, "frequency": t.frequency}) for t in self.env["iso.activity.template"].search([])
        ]
        return res

    @api.depends("year")
    def _compute_quarter_dates(self):
        """Propose the usual date of each quarter in the chosen year."""
        for w in self:
            for (_quarter, suffix), (_label, planned) in zip(QUARTERS, calendar_rules.audit_instances(w.year or 1)):
                w[f"date_{suffix}"] = planned if w.year else False

    @api.onchange("year")
    def _onchange_year(self):
        """Refresh the proposed name (the quarter dates follow the year by themselves)."""
        self.name = self.env._("ISO planning %s %s", self.company_id.name, self.year)

    @api.onchange("company_id")
    def _onchange_company(self):
        """Refresh the proposed name."""
        self.name = self.env._("ISO planning %s %s", self.company_id.name, self.year)

    @api.onchange("global_auditor_id")
    def _onchange_global_auditor(self):
        """Copy the chosen auditor to every audit line."""
        if self.global_auditor_id:
            self.audit_line_ids.user_id = self.global_auditor_id

    @api.onchange("global_responsible_id")
    def _onchange_global_responsible(self):
        """Copy the chosen responsible to every routine activity."""
        if self.global_responsible_id:
            self.activity_line_ids.user_id = self.global_responsible_id

    def action_create(self):
        """Create the calendar and its tasks (administrators only).

        Sends one digest per responsible and a summary to the administrators.
        """
        self.ensure_one()
        if not self.env.user.has_group("iso_sgc.group_iso_admin"):
            raise AccessError(self.env._("Only administrators can create the annual planning."))
        if any(not ln[f"user_{suffix}"] for ln in self.audit_line_ids for _quarter, suffix in QUARTERS):
            raise ValidationError(self.env._("Assign an auditor to every quarter of every internal-audit process."))
        if any(not ln.user_id for ln in self.activity_line_ids):
            raise ValidationError(self.env._("Assign a responsible to every routine activity."))
        calendar = self.env["iso.calendar"].create(
            {
                "name": self.name, "year": self.year, "company_id": self.company_id.id,
                "description": self.description,
            },
        )
        vals_list = []
        for ln in self.audit_line_ids:
            for quarter, suffix in QUARTERS:
                vals_list.append(
                    {
                        "calendar_id": calendar.id,
                        "name": calendar_rules.audit_task_name(ln.process_id.name, quarter),
                        "activity": "Auditoría Interna",
                        "frequency": "quarterly",
                        "label": quarter,
                        "user_id": ln[f"user_{suffix}"].id,
                        "date_deadline": self[f"date_{suffix}"],
                        "is_audit": True,
                        "audit_process_id": ln.process_id.id,
                    },
                )
        for ln in self.activity_line_ids:
            for label, planned in calendar_rules.frequency_instances(ln.frequency, self.year):
                vals_list.append(
                    {
                        "calendar_id": calendar.id,
                        "name": calendar_rules.routine_task_name(ln.name, label),
                        "activity": ln.name,
                        "frequency": ln.frequency,
                        "label": label,
                        "user_id": ln.user_id.id,
                        "date_deadline": planned,
                        "is_audit": False,
                    },
                )
        tasks = self.env["iso.calendar.task"].create(vals_list)
        # One digest per responsible (replaces the legacy per-user mail) and a summary for the administrators.
        for user in tasks.user_id:
            mine = tasks.filtered(lambda t: t.user_id == user)
            # Markup only for our own tags: names and dates are escaped when interpolated.
            items = Markup("").join(Markup("<li>%s (%s)</li>") % (t.name, t.date_deadline) for t in mine)
            calendar.message_post(
                body=Markup("%s<ul>%s</ul>")
                % (self.env._("%s, you were assigned %s tasks in %s:", user.name, len(mine), calendar.name), items),
                partner_ids=user.partner_id.ids,
                subtype_xmlid="mail.mt_comment",
            )
        calendar.message_post(
            body=self.env._("Annual planning %s published with %s tasks.", self.year, len(tasks)),
            partner_ids=tasks[:1]._admin_partners().ids,
            subtype_xmlid="mail.mt_comment",
        )
        return {
            "type": "ir.actions.act_window", "res_model": "iso.calendar", "res_id": calendar.id,
            "view_mode": "form", "target": "current",
        }


class IsoCalendarWizardAudit(models.TransientModel):
    """The four quarterly audits of one process in the planning wizard: a row of the audits grid.

    Choosing the auditor of the row fills the four quarters; each quarter can then be given to somebody else.
    Deleting the row leaves the process out of the planning.
    """
    _name = "iso.calendar.wizard.audit"
    _description = "Planning wizard: audits of a process"
    _order = "id"

    wizard_id = fields.Many2one(
        "iso.calendar.wizard", required=True, ondelete="cascade",
        help="Planning being created.",
    )
    process_id = fields.Many2one("iso.audit.process", required=True, help="Process audited in the four quarters.")
    user_id = fields.Many2one("res.users", "Auditor", help="Fills the four quarters of this process.")
    user_t1 = fields.Many2one(
        "res.users", "T1", compute="_compute_quarter_users", store=True, readonly=False,
        help="Auditor of this process in the first quarter.",
    )
    user_t2 = fields.Many2one(
        "res.users", "T2", compute="_compute_quarter_users", store=True, readonly=False,
        help="Auditor of this process in the second quarter.",
    )
    user_t3 = fields.Many2one(
        "res.users", "T3", compute="_compute_quarter_users", store=True, readonly=False,
        help="Auditor of this process in the third quarter.",
    )
    user_t4 = fields.Many2one(
        "res.users", "T4", compute="_compute_quarter_users", store=True, readonly=False,
        help="Auditor of this process in the fourth quarter.",
    )

    @api.depends("user_id")
    def _compute_quarter_users(self):
        """The auditor of the row is copied to its four quarters whenever it is chosen."""
        for ln in self.filtered("user_id"):
            for _quarter, suffix in QUARTERS:
                ln[f"user_{suffix}"] = ln.user_id


class IsoCalendarWizardActivity(models.TransientModel):
    """One routine activity, with its frequency, in the planning wizard."""
    _name = "iso.calendar.wizard.activity"
    _description = "Planning wizard: routine activity"
    _order = "id"

    wizard_id = fields.Many2one(
        "iso.calendar.wizard", required=True, ondelete="cascade",
        help="Planning being created.",
    )
    name = fields.Char(required=True, help="Name of the routine activity.")
    frequency = fields.Selection(
        FREQUENCIES, required=True, default="annual",
        help="How often it is done: it decides how many tasks are created.",
    )
    user_id = fields.Many2one("res.users", "Responsible", help="Who carries out this activity during the year.")


class IsoCalendarShareWizard(models.TransientModel):
    """Share an audit with people: grants them access to it and notifies them."""

    _name = "iso.calendar.share.wizard"
    _description = "Share an ISO audit"

    task_id = fields.Many2one("iso.calendar.task", required=True, help="Audit whose report is shared.")
    user_ids = fields.Many2many(
        "res.users", string="Users",
        help="Users who get access to the audit and are notified.",
    )
    extra_emails = fields.Char(help="Comma-separated addresses of people without a user: they get the notification only, no access.")
    message = fields.Text(help="Text added to the notification (optional).")

    def action_send(self):
        """Share an audit: grant access to the chosen users and notify them.

        Addresses typed in `extra_emails` receive the notice only, never access.
        """
        self.ensure_one()
        task = self.task_id
        task._check_actor()
        emails = [e.strip() for e in (self.extra_emails or "").split(",") if e.strip()]
        bad = [e for e in emails if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", e)]
        if bad:
            raise ValidationError(self.env._("Invalid email address: %s", ", ".join(bad)))
        if not self.user_ids and not emails:
            raise ValidationError(self.env._("Select at least one recipient."))
        if task.is_audit and self.user_ids:
            task._transition({"shared_user_ids": [(4, u.id) for u in self.user_ids]})
        text = self.env._("Internal audit report shared: %s.", task.name)
        body = Markup("%s<br/>%s") % (text, self.message) if self.message else Markup("%s") % text
        task.sudo().message_post(body=body, partner_ids=self.user_ids.partner_id.ids, subtype_xmlid="mail.mt_comment")
        if emails:
            self.env["mail.mail"].sudo().create(
                {"subject": task.name, "body_html": body, "email_to": ",".join(emails), "auto_delete": True},
            )
        return {"type": "ir.actions.act_window_close"}
