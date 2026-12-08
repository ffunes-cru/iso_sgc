from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

MAX_DESCRIPTION = 2000
PROTECTED_FIELDS = {"state", "is_verified", "verification_date", "owner_id", "cycle", "parent_finding_id"}
# The cause analysis is written only by its responsible: the owner assigns who does it, but cannot do it.
ANALYSIS_FIELDS = {"analysis_summary", "contingency_actions"}


class IsoFinding(models.Model):
    """Finding (non-conformity) or improvement opportunity.

    Workflow (ported from the legacy FindingDetails.tsx):
      pending_analysis -> pending_action -> pending_verification -> completed (every action was effective)
      any pending action rejected -> rejected
    Improvements skip the analysis step.

    When the owner verifies the last finished action:
      - no action was effective -> the finding starts again (a new round: back to the analysis, without limit);
        the actions of the previous round stay as history;
      - some were effective and some not -> pending_decision: the owner opens a linked finding for what was not
        effective (this one is completed) or closes it (cancelled).
    """

    _name = "iso.finding"
    _description = "ISO finding"
    _inherit = [
        "mail.thread", "mail.activity.mixin", "iso.workflow.mixin", "iso.attachment.mixin", "iso.reminder.mixin",
    ]
    _order = "id desc"
    _check_company_auto = True
    _mail_post_access = "read"  # anyone who can read a finding may comment on it
    # The reminder of a finding is about its cause analysis.
    _reminder_deadline = "analysis_deadline"
    _reminder_user = "analysis_user_id"
    _reminder_template = "mail_template_finding_analysis_reminder"

    def _reminder_domain(self):
        """Findings whose cause analysis is still to be written."""
        return [("state", "=", "pending_analysis"), ("analysis_user_id", "!=", False)]

    name = fields.Char(
        "Number", readonly=True, copy=False, default="New",
        help="Number of the finding, assigned automatically (H- corrective, M- improvement).",
    )
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda s: s.env.company, index=True,
        help="Company where the finding was detected.",
    )
    category = fields.Selection(
        [("corrective", "Corrective"), ("improvement", "Improvement")],
        required=True,
        default="corrective",
        help="Corrective: a deviation that needs a cause analysis. Improvement: an opportunity, without analysis.",
    )
    finding_date = fields.Date(required=True, default=fields.Date.context_today, help="Day the finding was detected.")
    # Dropdowns managed by the ISO administrators (Configuration); each list is independent of the others.
    origin_id = fields.Many2one(
        "iso.finding.origin", "Origin", required=True, ondelete="restrict", index=True, check_company=True,
        help="Where the finding comes from: an audit, a complaint, a supplier…",
    )
    type_id = fields.Many2one(
        "iso.finding.type", "Type", ondelete="restrict", index=True, check_company=True,
        help="Kind of finding. Required for corrective findings.",
    )
    process_id = fields.Many2one(
        "iso.finding.process", "Process", ondelete="restrict", index=True, check_company=True,
        help="Process that generates the deviation. Required for corrective findings.",
    )
    description = fields.Text(required=True, help="What was found (up to 2000 characters).")
    owner_id = fields.Many2one(
        "res.users", "Owner", required=True, default=lambda s: s.env.user, tracking=True,
        help="Who follows the finding: assigns the cause analysis and verifies that the actions were effective.",
    )
    analysis_user_id = fields.Many2one(
        "res.users", "Analysis responsible", tracking=True,
        help="Who writes the cause analysis and plans the actions. The owner assigns this person but cannot do the analysis.",
    )
    analysis_deadline = fields.Date(tracking=True, help="Date by which the cause analysis has to be done.")
    state = fields.Selection(
        [
            ("pending_analysis", "Pending analysis"),
            ("pending_action", "Pending action"),
            ("pending_verification", "Pending verification"),
            ("pending_decision", "Pending decision"),
            ("completed", "Completed"),
            ("cancelled", "Cancelled"),
            ("rejected", "Rejected"),
        ],
        default="pending_analysis",
        required=True,
        tracking=True,
        copy=False,
        index=True,
        group_expand="_expand_states",
        help="Stage of the finding. It changes by itself as the analysis, the actions and the verification are done.",
    )
    analysis_summary = fields.Text(help="Root cause of the deviation. Required to save the analysis.")
    contingency_actions = fields.Text(help="What was done right away to contain the problem.")
    action_ids = fields.One2many(
        "iso.finding.action", "finding_id", "Actions",
        help="Actions planned for this finding. The finding is not closed until all of them are reported.",
    )
    special_release_id = fields.Many2one(
        "iso.special.release", "Special release", ondelete="cascade", copy=False,
        help="Special release that raised this finding.",
    )
    change_request_id = fields.Many2one(
        "iso.change.request", "Change request", ondelete="cascade", copy=False,
        help="Change request that raised this finding.",
    )
    cycle = fields.Integer(
        "Round", default=1, readonly=True, copy=False,
        help="How many times the finding went through analysis and actions. It grows when no action was effective "
        "and the finding starts again.",
    )
    parent_finding_id = fields.Many2one(
        "iso.finding", "Continues finding", readonly=True, copy=False, index=True, ondelete="restrict",
        help="Finding whose actions were only partly effective and that this one continues.",
    )
    child_finding_ids = fields.One2many(
        "iso.finding", "parent_finding_id", "Continued in",
        help="Findings opened for the part of this one that was not effective.",
    )
    import_ref = fields.Char(
        "Import reference", readonly=True, copy=False, index=True,
        help="Reference the finding had in the spreadsheet it was imported from. It prevents importing it twice.",
    )
    is_verified = fields.Boolean(readonly=True, copy=False, help="Every finished action was verified as effective.")
    verification_date = fields.Datetime(
        readonly=True, copy=False,
        help="When the effectiveness of the actions was verified.",
    )
    # Derived (the legacy app stored these as arrays and kept them in sync by hand).
    pending_user_ids = fields.Many2many(
        "res.users",
        string="Pending on",
        compute="_compute_pending_user_ids",
        store=True,
        help="People the finding is waiting for right now.",
    )

    @api.model
    def _expand_states(self, states, domain=None, order=None):
        """Kanban columns in workflow order; the three open steps are always shown."""
        always = ("pending_analysis", "pending_action", "pending_verification")
        return [k for k, _label in self._fields["state"].selection if k in always or k in states]

    # ---------------------------------------------------------------- helpers
    def _planner(self):
        """Who may add actions: the analyst (corrective) or the owner (improvement)."""
        self.ensure_one()
        return self.owner_id if self.category == "improvement" else self.analysis_user_id

    def _check_can_add_action(self):
        """Raise unless the user is the planner (or an administrator) and the finding is pending action."""
        self.ensure_one()
        if self._is_iso_admin():
            pass
        elif self.env.user != self._planner():
            raise AccessError(self.env._("You are not allowed to add actions to this finding."))
        if self.state != "pending_action":
            raise UserError(self.env._("Actions can only be added while the finding is pending action."))

    def _current_actions(self):
        """Actions of the current round; those of earlier rounds are history and no longer count."""
        self.ensure_one()
        return self.action_ids.filtered(lambda a: a.cycle == self.cycle)

    def _check_owner(self):
        """Raise unless the user is the owner or an administrator."""
        self.ensure_one()
        if not (self._is_iso_admin() or self.env.user == self.owner_id):
            raise AccessError(self.env._("Only the finding owner can decide how the finding continues."))

    # ---------------------------------------------------------------- computes
    @api.depends("state", "owner_id", "analysis_user_id", "category", "action_ids.state", "action_ids.user_id")
    def _compute_pending_user_ids(self):
        for f in self:
            users = self.env["res.users"]
            if f.state == "pending_analysis":
                users = f.analysis_user_id
            elif f.state == "pending_action":
                users = f.action_ids.filtered(lambda a: a.state == "pending").user_id | f._planner()
            elif f.state in ("pending_verification", "pending_decision"):
                users = f.owner_id
            f.pending_user_ids = users

    next_step = fields.Char(
        "What's next", compute="_compute_next_step",
        help="Who has to do what for the finding to move on.",
    )

    @api.depends(
        "state", "category", "owner_id", "analysis_user_id", "action_ids.state", "action_ids.user_id",
        "child_finding_ids",
    )
    def _compute_next_step(self):
        for f in self:
            if f.state == "pending_analysis":
                f.next_step = self.env._("%s has to record the cause analysis.", f.analysis_user_id.name or self.env._("An analyst"))
            elif f.state == "pending_action":
                pending = f.action_ids.filtered(lambda a: a.state == "pending")
                if pending:
                    f.next_step = self.env._("Waiting for the actions of: %s.", ", ".join(pending.user_id.mapped("name")))
                else:
                    f.next_step = self.env._("%s has to add the actions.", f._planner().name or self.env._("The planner"))
            elif f.state == "pending_verification":
                f.next_step = self.env._("%s has to verify that each finished action was effective.", f.owner_id.name)
            elif f.state == "pending_decision":
                f.next_step = self.env._(
                    "Some actions were not effective. %s has to decide: open a linked finding for them, or close.",
                    f.owner_id.name,
                )
            elif f.state == "completed" and f.child_finding_ids:
                f.next_step = self.env._(
                    "Closed: what was not effective continues in %s.", ", ".join(f.child_finding_ids.mapped("name")),
                )
            elif f.state == "completed":
                f.next_step = self.env._("Closed: all actions were effective.")
            elif f.state == "cancelled":
                f.next_step = self.env._("Closed: an action was not effective or nothing was carried out.")
            else:
                f.next_step = self.env._("Closed: an action was rejected.")

    # ---------------------------------------------------------------- constraints
    @api.constrains("description")
    def _check_description_length(self):
        """The description is limited to 2000 characters (legacy rule)."""
        for f in self:
            if len(f.description or "") > MAX_DESCRIPTION:
                raise ValidationError(
                    self.env._("The description cannot exceed %s characters.", MAX_DESCRIPTION),
                )

    @api.constrains("category", "type_id", "process_id")
    def _check_corrective_fields(self):
        """Corrective findings need a type and a process."""
        for f in self:
            if f.category == "corrective" and not (f.type_id and f.process_id):
                raise ValidationError(self.env._("Type and process are required for corrective findings."))

    # ---------------------------------------------------------------- ORM
    @api.model_create_multi
    def create(self, vals_list):
        """Number the finding (H- or M- series); improvements skip the analysis and start pending action."""
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                # Legacy numbers improvements and corrective findings independently.
                code = "iso.finding.improvement" if vals.get("category") == "improvement" else "iso.finding"
                vals["name"] = self.env["ir.sequence"].next_by_code(code) or "New"
            # The web form always sends its default state, so test for "still the default" rather than "absent".
            if vals.get("category") == "improvement" and vals.get("state", "pending_analysis") == "pending_analysis":
                vals["state"] = "pending_action"
        findings = super().create(vals_list)
        for f in findings:
            f._schedule_analysis_activity()
            # Background findings (special releases, change requests) are not something the owner loaded by hand.
            if not (self.env.context.get("iso_background") or self.env.context.get("iso_import")):
                f._mail_created()
            if f.state == "pending_analysis":
                f._iso_mail("mail_template_finding_analysis_assigned", f.analysis_user_id)
        return findings

    def write(self, vals):
        """State-like fields can only change through the workflow; changing the analyst moves the analysis to-do."""
        self._check_protected(vals, PROTECTED_FIELDS)
        if ANALYSIS_FIELDS & set(vals) and not self.env.context.get("iso_transition") and not self._is_iso_admin():
            for f in self:
                if self.env.user != f.analysis_user_id:
                    raise AccessError(self.env._("Only the analysis responsible can write the cause analysis."))
        analysts = {f.id: f.analysis_user_id for f in self}
        res = super().write(vals)
        if "analysis_user_id" in vals or "analysis_deadline" in vals:
            for f in self.filtered(lambda r: r.state == "pending_analysis"):
                f.sudo().activity_unlink(["mail.mail_activity_data_todo"])
                f._schedule_analysis_activity()
                # Only a new analyst is told; saving again without changing it sends nothing.
                if f.analysis_user_id != analysts[f.id]:
                    f._iso_mail("mail_template_finding_analysis_assigned", f.analysis_user_id)
        return res

    def _mail_created(self):
        """Confirm to the owner that the finding was recorded (also when somebody else loaded it for them)."""
        for f in self:
            template = self.env.ref("iso_sgc.mail_template_finding_created", raise_if_not_found=False)
            if template and f.owner_id.partner_id.email:
                template.sudo().send_mail(f.id, email_layout_xmlid="mail.mail_notification_light")

    def _schedule_analysis_activity(self):
        """Give the analyst a to-do for the cause analysis, due on its deadline."""
        self.ensure_one()
        if self.state == "pending_analysis" and self.analysis_user_id:
            # Odoo's generic "assigned to you" mail is skipped: the analyst gets ours, which says what to do.
            self.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=self.analysis_deadline or fields.Date.context_today(self),
                user_id=self.analysis_user_id.id,
                summary=self.env._("Cause analysis for %s", self.name),
            )

    @api.model
    def _option(self, name):
        """Id of one of the dropdown options the code uses (see `SYSTEM_XMLIDS`), e.g. `finding_process_other`."""
        return self.env.ref(f"iso_sgc.{name}").id

    @api.model
    def _create_with_action(self, vals, action_name, user, deadline):
        """Background corrective finding that skips the analysis (born pending_action) with its single action.

        Used when another process (special release, change request) needs somebody to do something.
        The current user must be the planner (analyst) or an administrator, as for any other action.
        """
        finding = self.with_context(iso_background=True).create(
            {**vals, "category": "corrective", "state": "pending_action"},
        ).with_env(self.env)
        self.env["iso.finding.action"].create(
            {"finding_id": finding.id, "name": action_name, "user_id": user.id, "date_deadline": deadline},
        )
        return finding

    # ---------------------------------------------------------------- workflow
    def action_save_analysis(self):
        """Analysis done -> pending_action. Allowed to the analysis responsible and to admins (not to the owner)."""
        for f in self:
            if f.state != "pending_analysis":
                raise UserError(self.env._("The finding is not pending analysis."))
            if not (f._is_iso_admin() or self.env.user == f.analysis_user_id):
                raise AccessError(self.env._("You are not allowed to save the analysis of this finding."))
            if not (f.analysis_summary or "").strip():
                raise ValidationError(self.env._("The analysis summary is required."))
            f.sudo().activity_feedback(["mail.mail_activity_data_todo"])
            f._transition({"state": "pending_action"})
        return True

    def action_open_special_release(self):
        """Go to the special release this finding was created for (from the finding or from the agenda)."""
        self.ensure_one()
        if not self.special_release_id:
            raise UserError(self.env._("This finding is not linked to a special release."))
        return {
            "type": "ir.actions.act_window",
            "res_model": "iso.special.release",
            "res_id": self.special_release_id.id,
            "view_mode": "form",
            "target": "current",
        }

    def _after_action_executed(self):
        """Re-evaluate the finding after an action left `pending`."""
        self.ensure_one()
        actions = self._current_actions()
        if any(a.state == "pending" for a in actions):
            return
        if any(a.state == "rejected" for a in actions):
            self._transition({"state": "rejected"})
        elif not any(a.state == "finished" for a in actions):
            # Deviation from legacy: with only cancelled actions nothing can be verified,
            # which used to leave the finding stuck in pending_verification forever.
            self._transition({"state": "cancelled"})
        else:
            self._transition({"state": "pending_verification"})
            self.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=fields.Date.context_today(self),
                user_id=self.owner_id.id,
                summary=self.env._("Verify effectiveness of %s", self.name),
            )

    def _after_action_verified(self):
        """When every finished action of the round is verified, decide how the finding goes on.

        All effective: completed. None effective: it starts again. Mixed: the owner decides (`pending_decision`).
        The owner is told the outcome when somebody else recorded it.
        """
        self.ensure_one()
        if self.state != "pending_verification":
            return
        finished = self._current_actions().filtered(lambda a: a.state == "finished")
        if any(a.verification_state == "unverified" for a in finished):
            return
        effective = finished.filtered(lambda a: a.verification_state == "ok")
        self.sudo().activity_feedback(["mail.mail_activity_data_todo"])
        if effective == finished:
            self._transition({"state": "completed", "is_verified": True, "verification_date": fields.Datetime.now()})
            self.sudo().message_post(body=self.env._("Every action was effective: the finding is completed."))
        elif not effective:
            self._restart()
        else:
            self._transition({"state": "pending_decision", "verification_date": fields.Datetime.now()})
            self.sudo().message_post(
                body=self.env._(
                    "%s of %s actions were not effective. The owner has to decide how the finding continues.",
                    len(finished - effective), len(finished),
                ),
            )
            self._schedule_todo_quietly(
                date_deadline=fields.Date.context_today(self),
                user_id=self.owner_id.id,
                summary=self.env._("Decide how %s continues", self.name),
            )
        self._iso_mail("mail_template_finding_effectiveness", self.owner_id)

    def _restart(self):
        """No action was effective: a new round. The old actions stay as history and the analysis is done again.

        There is no limit of rounds. The previous analysis is kept in the chatter.
        """
        self.ensure_one()
        previous = self.analysis_summary
        corrective = self.category == "corrective"
        self._transition(
            {
                "state": "pending_analysis" if corrective else "pending_action",
                "cycle": self.cycle + 1,
                "is_verified": False,
                "verification_date": False,
                "analysis_summary": False,
                "contingency_actions": False,
                "analysis_deadline": False,
            },
        )
        note = self.env._("No action was effective: the finding starts again (round %s).", self.cycle)
        if previous:
            note = Markup("%s<br/>%s") % (note, self.env._("Previous cause analysis: %s", previous))
        self.sudo().message_post(body=note)
        # The analyst's to-do is scheduled by `write` (the analysis deadline was reset); the mail is sent here
        # because the analyst did not change.
        if corrective:
            self._iso_mail("mail_template_finding_analysis_assigned", self.analysis_user_id)

    # ---------------------------------------------------------------- decision (mixed effectiveness)
    def _check_pending_decision(self):
        self.ensure_one()
        self._check_owner()
        if self.state != "pending_decision":
            raise UserError(self.env._("The finding is not waiting for a decision."))

    def action_open_linked_finding(self):
        """The owner opens a new finding for what was not effective; this one is completed.

        The new finding inherits company, category, origin, type, process and description, and links back here.
        """
        self._check_pending_decision()
        new = self.create(
            {
                "company_id": self.company_id.id,
                "category": self.category,
                "origin_id": self.origin_id.id,
                "type_id": self.type_id.id,
                "process_id": self.process_id.id,
                "description": self.description,
                "owner_id": self.owner_id.id,
                "analysis_user_id": self.analysis_user_id.id,
                "parent_finding_id": self.id,
            },
        )
        self.sudo().activity_feedback(["mail.mail_activity_data_todo"])
        self._transition({"state": "completed"})
        self.sudo().message_post(
            body=self.env._("The effective actions are fulfilled. What was not effective continues in %s.", new.name),
        )
        new.sudo().message_post(body=self.env._("Opened to continue %s, whose actions were only partly effective.", self.name))
        return {
            "type": "ir.actions.act_window", "res_model": "iso.finding", "res_id": new.id,
            "view_mode": "form", "target": "current",
        }

    def action_close_not_effective(self):
        """The owner closes the finding without opening a new one: it ends cancelled (not fully effective)."""
        self._check_pending_decision()
        self.sudo().activity_feedback(["mail.mail_activity_data_todo"])
        self._transition({"state": "cancelled"})
        self.sudo().message_post(body=self.env._("Closed by the owner without opening a new finding."))
        return True
