
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.iso_sgc.tools import calendar_rules

TASK_STATES = [("not_started", "Not started"), ("in_progress", "In progress"), ("done", "Done")]
FREQUENCIES = [("annual", "Annual"), ("semester", "Semester"), ("quarterly", "Quarterly"), ("monthly", "Monthly")]
STRUCTURAL_FIELDS = {
    "calendar_id", "name", "activity", "frequency", "label", "user_id", "date_deadline", "is_audit", "audit_process_id",
}
BUSINESS_FIELDS = {"comments", "date_completed", "audited_personnel", "scope", "criteria", "strengths", "line_ids"}


class IsoCalendar(models.Model):
    """One year of planning (e.g. "ISO planning TMC 2027") that groups its tasks. Only administrators create or edit it."""
    _name = "iso.calendar"
    _description = "ISO annual planning"
    _inherit = ["mail.thread"]
    _order = "year desc, id desc"
    _mail_post_access = "read"

    name = fields.Char(required=True, tracking=True, help="Name of the planning, e.g. the company and the year.")
    year = fields.Integer(
        required=True, default=lambda s: fields.Date.context_today(s).year + 1,
        help="Year the planning covers.",
    )
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda s: s.env.company, index=True,
        help="Company the planning belongs to.",
    )
    description = fields.Text(tracking=True, help="Notes about this planning (optional).")
    task_ids = fields.One2many(
        "iso.calendar.task", "calendar_id", "Tasks",
        help="Internal audits and routine activities of the year.",
    )
    task_count = fields.Integer(compute="_compute_stats", help="Number of tasks of the planning.")
    done_count = fields.Integer(compute="_compute_stats", help="Number of finished tasks.")
    overdue_count = fields.Integer(
        compute="_compute_stats",
        help="Number of tasks past their deadline that are not finished.",
    )

    @api.depends("task_ids.state", "task_ids.date_deadline")
    def _compute_stats(self):
        today = fields.Date.context_today(self)
        for c in self:
            c.task_count = len(c.task_ids)
            c.done_count = len(c.task_ids.filtered(lambda t: t.state == "done"))
            c.overdue_count = len(c.task_ids.filtered(lambda t: t.state != "done" and t.date_deadline < today))

    # ---------------------------------------------------------------- progress report
    def _check_progress_access(self):
        """The progress report covers every task, so only administrators may print or send it."""
        if not self.env.user.has_group("iso_sgc.group_iso_admin"):
            raise AccessError(self.env._("Only administrators can print or send the progress of a planning."))

    def _progress_data(self):
        """Figures of the progress report (`report/iso_calendar_progress.xml`).

        Totals by status, the audits as a grid (one row per process, one cell per quarter) and the routine tasks.
        """
        self.ensure_one()
        self._check_progress_access()
        today = fields.Date.context_today(self)
        tasks = self.task_ids
        labels = dict(tasks._fields["state"]._description_selection(self.env))
        overdue_label = self.env._("Overdue")

        def status(task):
            return overdue_label if task.is_overdue else labels[task.state]

        audits = tasks.filtered("is_audit")
        quarters = [q for q, _month, _day in calendar_rules.AUDIT_QUARTERS]
        audit_rows = []
        for process in audits.audit_process_id.sorted("sequence"):
            cells = []
            for quarter in quarters:
                task = audits.filtered(lambda t: t.audit_process_id == process and t.label == quarter)[:1]
                cells.append(
                    {"status": status(task), "user": task.user_id.name, "date": task.date_completed or task.date_deadline}
                    if task else None,
                )
            audit_rows.append({"process": process.name, "cells": cells})
        lines = audits.line_ids
        done = len(tasks.filtered(lambda t: t.state == "done"))
        return {
            "today": today,
            "total": len(tasks),
            "done": done,
            "in_progress": len(tasks.filtered(lambda t: t.state == "in_progress")),
            "not_started": len(tasks.filtered(lambda t: t.state == "not_started")),
            "overdue": len(tasks.filtered("is_overdue")),
            "percent": round(100 * done / len(tasks)) if tasks else 0,
            "quarters": quarters,
            "audit_rows": audit_rows,
            "opportunities": len(lines.filtered(lambda ln: ln.kind == "opportunity")),
            "minor": len(lines.filtered(lambda ln: ln.kind == "minor")),
            "major": len(lines.filtered(lambda ln: ln.kind == "major")),
            "findings": len(lines.filtered("finding_id")),
            "routine": (tasks - audits).sorted(lambda t: (t.date_deadline, t.id)),
            "status": {t.id: status(t) for t in tasks},
        }

    def action_print_progress(self):
        """Print the progress report of the planning (administrators)."""
        self._check_progress_access()
        return self.env.ref("iso_sgc.action_report_iso_calendar_progress").report_action(self)

    def action_send_progress(self):
        """Open the mail composer with the progress report attached, to choose who receives it (administrators)."""
        self.ensure_one()
        self._check_progress_access()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Send the progress"),
            "res_model": "mail.compose.message",
            "view_mode": "form",
            "target": "new",
            "context": {
                "default_model": "iso.calendar",
                "default_res_ids": self.ids,
                "default_template_id": self.env.ref("iso_sgc.mail_template_calendar_progress").id,
                "default_composition_mode": "comment",
            },
        }

    def action_view_task_calendar(self):
        """Open the tasks of this planning on the calendar (also as a list)."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.name,
            "res_model": "iso.calendar.task",
            "view_mode": "calendar,list,form",
            "domain": [("calendar_id", "=", self.id)],
            "context": {"default_calendar_id": self.id, "initial_date": f"{self.year}-01-01"},
        }

    def action_add_task(self):
        """Add one more task to this planning (administrators): an extra audit or activity that was not generated."""
        self.ensure_one()
        if not self.env.user.has_group("iso_sgc.group_iso_admin"):
            raise AccessError(self.env._("Only administrators can change the planning of a task."))
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Add a task"),
            "res_model": "iso.calendar.task",
            "view_mode": "form",
            "target": "current",
            "context": {"default_calendar_id": self.id},
        }


class IsoCalendarTask(models.Model):
    """One planned occurrence: an internal audit of a process in a quarter, or a routine SGC activity.

    The responsible executes it. A finished audit is locked for non-administrators, and audits are visible
    only to the people involved (see `security/iso_rules.xml`).
    """
    _name = "iso.calendar.task"
    _description = "ISO calendar task"
    _inherit = ["mail.thread", "mail.activity.mixin", "iso.workflow.mixin", "iso.reminder.mixin"]
    _order = "date_deadline, id"
    _mail_post_access = "read"
    _reminder_template = "mail_template_task_reminder"

    def _reminder_domain(self):
        """Tasks that are not finished."""
        return [("state", "!=", "done")]

    calendar_id = fields.Many2one(
        "iso.calendar", required=True, ondelete="cascade", index=True,
        help="Annual planning this task belongs to.",
    )
    company_id = fields.Many2one(
        related="calendar_id.company_id", store=True, index=True,
        help="Company of the planning.",
    )
    name = fields.Char(required=True, help="Name of the task, with its instance (e.g. the quarter).")
    activity = fields.Char("Activity", help="Original activity name (without the instance label).")
    frequency = fields.Selection(
        FREQUENCIES, required=True, default="annual",
        help="How often the activity is done in the year.",
    )
    label = fields.Char("Instance", help="T1…T4, Semestre 1, Enero, Ad-hoc…")
    user_id = fields.Many2one(
        "res.users", "Responsible", required=True, tracking=True,
        help="Who carries out the task: the auditor or the responsible of the activity.",
    )
    date_deadline = fields.Date(
        "Deadline", required=True, tracking=True,
        help="Date by which the task has to be finished.",
    )
    state = fields.Selection(
        TASK_STATES, default="not_started", required=True, tracking=True, copy=False, index=True,
        help="Progress of the task. It changes with the Start, Finish and Reopen buttons.",
    )
    comments = fields.Text(help="Comment on the task; for an audit, its conclusion. Required to finish.")
    date_completed = fields.Date("Execution date", copy=False, help="Day the task was carried out.")
    # audits
    is_audit = fields.Boolean(
        "Internal audit", index=True,
        help="The task is an internal audit: it has a report and only the people involved see it.",
    )
    audit_process_id = fields.Many2one(
        "iso.audit.process", "Audited process",
        help="Process that this audit reviews.",
    )
    process_objective = fields.Text(
        related="audit_process_id.objective", string="Objective",
        help="Objective of the audited process.",
    )
    process_clause_ids = fields.Many2many(related="audit_process_id.clause_ids", string="Clauses")
    process_deliverable_ids = fields.One2many(
        related="audit_process_id.deliverable_ids", string="Deliverables",
        help="What to check in the audited process and with which evidence.",
    )
    audited_personnel = fields.Char(help="People who were audited. Required to finish an audit.")
    scope = fields.Text(help="Scope of the audit. It starts with the text set for the company.")
    criteria = fields.Text(help="Criteria the audit is checked against (the standard, the documents of the SGC…).")
    strengths = fields.Text(help="Strengths found during the audit.")
    line_ids = fields.One2many(
        "iso.audit.line", "task_id", "Audit findings",
        help="Improvement opportunities and nonconformities noted in the audit; each can raise a finding.",
    )
    shared_user_ids = fields.Many2many(
        "res.users", "iso_calendar_task_shared_rel", "task_id", "user_id", "Shared with",
        help="Users the audit report was shared with: they can see it.",
    )
    can_edit = fields.Boolean(compute="_compute_can_edit", help="The current user may fill in this task.")
    is_overdue = fields.Boolean(
        compute="_compute_is_overdue",
        help="The deadline passed and the task is not finished.",
    )

    # ---------------------------------------------------------------- helpers
    def _is_locked(self):
        """A finished audit can only be changed by administrators."""
        self.ensure_one()
        return self.is_audit and self.state == "done" and not self._is_iso_admin()

    def _check_actor(self):
        """Raise unless the current user is the task's responsible or an administrator."""
        self.ensure_one()
        if not (self._is_iso_admin() or self.env.user == self.user_id):
            raise AccessError(self.env._("Only the responsible or an administrator can do this."))

    @api.depends_context("uid")
    @api.depends("user_id", "state", "is_audit")
    def _compute_can_edit(self):
        for t in self:
            t.can_edit = (t._is_iso_admin() or self.env.user == t.user_id) and not t._is_locked()

    @api.depends("date_deadline", "state")
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for t in self:
            t.is_overdue = bool(t.state != "done" and t.date_deadline and t.date_deadline < today)

    def _admin_partners(self):
        """Contacts of every ISO administrator (recipients of completion notices)."""
        group = self.env.ref("iso_sgc.group_iso_admin")
        return self.env["res.users"].sudo().search([("all_group_ids", "in", group.id)]).partner_id

    def _schedule_activity(self):
        """Give the responsible a to-do on the task, due on the task's deadline."""
        for t in self:
            t.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=t.date_deadline,
                user_id=t.user_id.id,
                summary=t.name,
            )

    # ---------------------------------------------------------------- ORM
    @api.model_create_multi
    def create(self, vals_list):
        """Fill what the legacy app derived from the name (audit flag, label, scope, criteria) and schedule the to-do."""
        for vals in vals_list:
            if "is_audit" not in vals:
                vals["is_audit"] = calendar_rules.guess_is_audit(vals.get("name"), vals.get("activity"))
            if not vals.get("label"):
                vals["label"] = "Ad-hoc"
            if not vals.get("activity"):
                vals["activity"] = "Auditoría Interna" if vals["is_audit"] else vals.get("name")
            if vals["is_audit"]:
                calendar = self.env["iso.calendar"].browse(vals.get("calendar_id"))
                vals.setdefault("scope", calendar.company_id.iso_audit_scope or False)
                vals.setdefault("criteria", calendar_rules.DEFAULT_AUDIT_CRITERIA)
        tasks = super().create(vals_list)
        tasks._schedule_activity()
        return tasks

    def write(self, vals):
        """Enforce who may change what.

        Administrators plan (responsible, deadline, name); the responsible edits the execution fields unless the audit
        is locked; a finished task cannot be re-planned. Re-planning moves the to-do and notifies the new responsible.
        """
        keys = set(vals)
        if not self.env.context.get("iso_transition"):
            if not self._is_iso_admin():
                if (STRUCTURAL_FIELDS | {"state", "shared_user_ids"}) & keys:
                    raise AccessError(self.env._("Only administrators can change the planning of a task."))
                if BUSINESS_FIELDS & keys:
                    for t in self:
                        t._check_actor()
                        if t._is_locked():
                            raise AccessError(self.env._("A finished internal audit can only be modified by administrators."))
            elif "state" in keys:
                raise AccessError(self.env._("Use the workflow buttons to change the status."))
            if {"user_id", "date_deadline"} & keys and any(t.state == "done" for t in self):
                raise UserError(self.env._("A finished task cannot be reassigned or rescheduled."))
        old_users = {t.id: t.user_id for t in self}
        res = super().write(vals)
        if "user_id" in keys or "date_deadline" in keys:
            for t in self.filtered(lambda r: r.state != "done"):
                t.sudo().activity_unlink(["mail.mail_activity_data_todo"])
                t._schedule_activity()
                if "user_id" in keys and old_users[t.id] != t.user_id:
                    t.sudo().message_post(
                        body=self.env._("Task reassigned to %s. Deadline: %s.", t.user_id.name, t.date_deadline),
                        partner_ids=t.user_id.partner_id.ids,
                        subtype_xmlid="mail.mt_comment",
                    )
        return res

    # ---------------------------------------------------------------- workflow
    def action_start(self):
        """Mark a task that has not started as in progress (responsible or administrator)."""
        for t in self:
            t._check_actor()
            if t.state != "not_started":
                raise UserError(self.env._("Only a task that has not started can be started."))
            t._transition({"state": "in_progress"})
        return True

    def action_finish(self):
        """Finish the task (responsible or administrator).

        Needs a comment; an audit also needs the audited personnel and a conclusion without template placeholders.
        Closes the to-do and, when the responsible finished it, notifies the administrators.
        """
        for t in self:
            t._check_actor()
            if t.state == "done":
                raise UserError(self.env._("The task is already finished."))
            if not (t.comments or "").strip():
                raise ValidationError(self.env._("A comment / audit conclusion is required to finish the task."))
            if t.is_audit and calendar_rules.has_template_placeholders(t.comments):
                raise ValidationError(
                    self.env._("Adapt the conclusion template (replace the [bracketed] placeholders) before finishing."),
                )
            if t.is_audit and not (t.audited_personnel or "").strip():
                raise ValidationError(self.env._("The audited personnel is required to finish an internal audit."))
            t._transition({"state": "done", "date_completed": t.date_completed or fields.Date.context_today(t)})
            t.sudo().activity_feedback(["mail.mail_activity_data_todo"])
            if self.env.user == t.user_id:
                t.sudo().message_post(
                    body=self.env._("%s completed the task \"%s\".", self.env.user.name, t.name),
                    partner_ids=(t._admin_partners() - self.env.user.partner_id).ids,
                    subtype_xmlid="mail.mt_comment",
                )
        return True

    def action_reopen(self):
        """Reopen a finished task (an audit: administrators only) and give the responsible a to-do again."""
        for t in self:
            t._check_actor()
            if t.state != "done":
                raise UserError(self.env._("Only a finished task can be reopened."))
            if t.is_audit and not t._is_iso_admin():
                raise AccessError(self.env._("A finished internal audit can only be reopened by administrators."))
            t._transition({"state": "in_progress", "date_completed": False})
            t._schedule_activity()
        return True

    def action_insert_conclusion_template(self):
        """Pre-fill the conclusion with the standard text; finishing is refused until its placeholders are replaced."""
        for t in self:
            t._check_actor()
            if t._is_locked():
                raise AccessError(self.env._("A finished internal audit can only be modified by administrators."))
            if not (t.comments or "").strip():
                t.comments = calendar_rules.conclusion_template(t.audit_process_id.name or t.activity or t.name)
        return True


class IsoAuditLine(models.Model):
    """Opportunity / minor NC / major NC noted in an audit; 'confirming' raises the corresponding finding."""

    _name = "iso.audit.line"
    _description = "ISO audit finding line"
    _order = "kind, id"

    task_id = fields.Many2one(
        "iso.calendar.task", required=True, ondelete="cascade", index=True,
        help="Internal audit in which this was noted.",
    )
    kind = fields.Selection(
        [("opportunity", "Improvement opportunity"), ("minor", "Minor nonconformity"), ("major", "Major nonconformity")],
        required=True,
        help="What was found: an improvement opportunity or a minor or major nonconformity.",
    )
    text = fields.Text(required=True, help="Description of what was found.")
    process_id = fields.Many2one(
        "iso.finding.process", "Originating process", ondelete="restrict", help="Required for nonconformities.",
    )
    user_id = fields.Many2one(
        "res.users", "Responsible",
        help="Who takes it: the responsible of the action (opportunity) or of the cause analysis (nonconformity).",
    )
    date_deadline = fields.Date("Deadline", help="Deadline of the action or of the cause analysis.")
    finding_id = fields.Many2one(
        "iso.finding", "Finding", readonly=True, copy=False,
        help="Finding raised from this item. Once it exists, the item can no longer be changed.",
    )
    can_confirm = fields.Boolean(
        compute="_compute_can_confirm",
        help="The current user may raise the finding of this item.",
    )

    @api.depends_context("uid")
    @api.depends("finding_id", "task_id.state", "task_id.user_id", "task_id.is_audit")
    def _compute_can_confirm(self):
        for ln in self:
            t = ln.task_id
            ln.can_confirm = bool(
                not ln.finding_id and ln.id and (t._is_iso_admin() or self.env.user == t.user_id) and not t._is_locked(),
            )

    def _check_task_editable(self):
        """Raise unless the user may edit the task's audit lines (responsible or admin, task not locked)."""
        for ln in self:
            t = ln.task_id
            if not self.env.context.get("iso_transition") and not t._is_iso_admin():
                t._check_actor()
                if t._is_locked():
                    raise AccessError(self.env._("A finished internal audit can only be modified by administrators."))

    @api.model_create_multi
    def create(self, vals_list):
        """Create lines only on a task the user may edit."""
        lines = super().create(vals_list)
        lines._check_task_editable()
        return lines

    def write(self, vals):
        """Edit lines only on an editable task; a line linked to a finding is frozen."""
        self._check_task_editable()
        if not self.env.context.get("iso_transition") and any(ln.finding_id for ln in self):
            raise UserError(self.env._("A confirmed item is linked to a finding and can no longer be edited."))
        return super().write(vals)

    def unlink(self):
        """Delete lines only on an editable task; a line linked to a finding cannot be deleted."""
        self._check_task_editable()
        if any(ln.finding_id for ln in self):
            raise UserError(self.env._("A confirmed item is linked to a finding and cannot be deleted."))
        return super().unlink()

    def action_confirm(self):
        """Raise the finding: opportunity -> improvement (already pending action); NC -> corrective (pending analysis)."""
        option = self.env["iso.finding"]._option
        for ln in self:
            t = ln.task_id
            t._check_actor()
            if t._is_locked():
                raise AccessError(self.env._("A finished internal audit can only be modified by administrators."))
            if ln.finding_id:
                raise UserError(self.env._("This item is already linked to a finding."))
            if not (ln.text or "").strip():
                raise ValidationError(self.env._("Write a description before linking the finding."))
            if not ln.user_id:
                raise ValidationError(self.env._("Select a responsible."))
            if not ln.date_deadline:
                raise ValidationError(self.env._("Select a deadline."))
            if ln.kind != "opportunity" and not ln.process_id:
                raise ValidationError(self.env._("Fill in the process that generates the deviation."))
            base = {
                "company_id": t.company_id.id,
                "finding_date": fields.Date.context_today(ln),
                "origin_id": option("finding_origin_internal_audit"),
                "owner_id": self.env.user.id,
            }
            if ln.kind == "opportunity":
                finding = self.env["iso.finding"].create(
                    {
                        **base,
                        "category": "improvement",
                        "type_id": option("finding_type_improvement"),
                        "process_id": option("finding_process_improvement"),
                        "description": self.env._(
                            "Improvement opportunities detected during the internal audit (%s)", t.name,
                        ),
                    },
                )
                self.env["iso.finding.action"].create(
                    {"finding_id": finding.id, "name": ln.text, "user_id": ln.user_id.id, "date_deadline": ln.date_deadline},
                )
            else:
                label = self.env._("Minor nonconformities") if ln.kind == "minor" else self.env._("Major nonconformities")
                finding = self.env["iso.finding"].create(
                    {
                        **base,
                        "category": "corrective",
                        "type_id": option("finding_type_minor_nc" if ln.kind == "minor" else "finding_type_major_nc"),
                        "process_id": ln.process_id.id,
                        "description": self.env._(
                            "%s detected during the internal audit (%s) - Detail: %s", label, t.name, ln.text,
                        ),
                        "analysis_user_id": ln.user_id.id,
                        "analysis_deadline": ln.date_deadline,
                    },
                )
            ln.sudo().with_context(iso_transition=True).write({"finding_id": finding.id})
        return True
