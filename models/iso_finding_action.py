from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

PLANNING_FIELDS = {"name", "user_id", "date_deadline"}
PROTECTED_FIELDS = {"state", "execution_date", "verification_state", "verification_date", "finding_id", "cycle"}


class IsoFindingAction(models.Model):
    """An action of a finding: reported by its responsible and verified by the finding's owner."""
    _name = "iso.finding.action"
    _description = "ISO finding action"
    _inherit = [
        "mail.thread", "mail.activity.mixin", "iso.workflow.mixin", "iso.attachment.mixin", "iso.reminder.mixin",
    ]
    _order = "date_deadline, id"
    _mail_post_access = "read"
    _reminder_template = "mail_template_action_reminder"

    def _reminder_domain(self):
        """Actions nobody reported yet, of findings that are still waiting for them."""
        return [("state", "=", "pending"), ("finding_id.state", "=", "pending_action")]

    finding_id = fields.Many2one(
        "iso.finding", required=True, ondelete="cascade", index=True,
        help="Finding this action belongs to.",
    )
    company_id = fields.Many2one(related="finding_id.company_id", store=True, help="Company of the finding.")
    special_release_id = fields.Many2one(
        related="finding_id.special_release_id", string="Special release",
        help="Special release behind the finding of this action.",
    )
    cycle = fields.Integer(
        "Round", default=1, readonly=True, copy=False,
        help="Round of the finding in which the action was planned. Actions of earlier rounds are history.",
    )
    is_history = fields.Boolean(
        "From an earlier round", compute="_compute_is_history",
        help="The finding started again after this action; it no longer counts for closing it.",
    )
    name = fields.Text("Description", required=True, help="What has to be done.")
    user_id = fields.Many2one(
        "res.users", "Responsible", required=True, tracking=True,
        help="Who has to do it and report the outcome.",
    )
    date_deadline = fields.Date(
        "Deadline", required=True, tracking=True,
        help="Date by which the action has to be done.",
    )
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("finished", "Finished"),
            ("cancelled", "Cancelled"),
            ("rejected", "Rejected"),
        ],
        default="pending",
        required=True,
        tracking=True,
        copy=False,
        help="Outcome reported by the responsible: finished, cancelled or rejected.",
    )
    implementation_comment = fields.Text(help="Report of what was done. Required to finish, cancel or reject.")
    execution_date = fields.Datetime(readonly=True, copy=False, help="When the responsible reported the outcome.")
    verification_state = fields.Selection(
        [("unverified", "Not verified"), ("ok", "Effective"), ("nok", "Not effective")],
        default="unverified",
        required=True,
        tracking=True,
        copy=False,
        help="Whether the owner of the finding found the action effective.",
    )
    verification_comment = fields.Text(help="Comment of the owner on the effectiveness.")
    verification_date = fields.Datetime(readonly=True, copy=False, help="When the owner verified the action.")

    @api.depends("cycle", "finding_id.cycle")
    def _compute_is_history(self):
        for a in self:
            a.is_history = a.cycle < a.finding_id.cycle

    # ---------------------------------------------------------------- ORM
    @api.model_create_multi
    def create(self, vals_list):
        """Actions can only be added by the planner while the finding is pending action, with a future deadline."""
        today = fields.Date.context_today(self)
        for vals in vals_list:
            finding = self.env["iso.finding"].browse(vals.get("finding_id"))
            if not finding.exists():
                raise ValidationError(self.env._("An action must belong to a finding."))
            finding._check_can_add_action()
            vals["cycle"] = finding.cycle
            deadline = fields.Date.to_date(vals.get("date_deadline"))
            # Imported actions keep their real deadline, even if it already passed.
            if deadline and deadline < today and not self.env.context.get("iso_import"):
                raise ValidationError(self.env._("The deadline of an action cannot be in the past."))
        # Odoo's generic "You have been assigned to…" mail is skipped: the responsible gets ours, once.
        quiet = self.with_context(mail_auto_subscribe_no_notify=True)
        actions = super(IsoFindingAction, quiet).create(vals_list).with_env(self.env)
        actions._schedule_todo()
        for a in actions:
            a._iso_mail("mail_template_action_assigned", a.user_id)
            a.finding_id.sudo().message_post(body=self.env._("Action assigned to %s: %s", a.user_id.name, a.name))
        return actions

    def write(self, vals):
        """Only the planner (or an administrator) changes what, who or when; workflow fields only through the workflow.

        Re-planning an open action moves its to-do.
        """
        self._check_protected(vals, PROTECTED_FIELDS)
        if PLANNING_FIELDS & set(vals) and not self.env.context.get("iso_transition") and not self._is_iso_admin():
            # The responsible reports an action; only the planner (or an admin) decides what, who and when.
            for a in self:
                if self.env.user != a.finding_id._planner():
                    raise AccessError(self.env._("Only the planner can change what, who or when of an action."))
        responsibles = {a.id: a.user_id for a in self}
        res = super(IsoFindingAction, self.with_context(mail_auto_subscribe_no_notify=True)).write(vals)
        if {"user_id", "date_deadline"} & set(vals):
            for a in self.filtered(lambda r: r.state == "pending"):
                a.sudo().activity_unlink(["mail.mail_activity_data_todo"])
                a._schedule_todo()
                # Only a new responsible is told; the previous one just loses the to-do.
                if a.user_id != responsibles[a.id]:
                    a._iso_mail("mail_template_action_assigned", a.user_id)
        return res

    def _schedule_todo(self):
        """Give the responsible a to-do on the action, due on its deadline."""
        for a in self:
            # Odoo's generic "assigned to you" mail is skipped: the responsible gets ours (see `create`/`write`).
            a.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=a.date_deadline,
                user_id=a.user_id.id,
                summary=self.env._("Action for %s", a.finding_id.name),
                note=a.name,
            )

    # ---------------------------------------------------------------- workflow
    def action_execute(self, state, comment=None):
        """The responsible reports the outcome. A comment is mandatory (legacy rule)."""
        self.ensure_one()
        if state not in ("finished", "cancelled", "rejected"):
            raise UserError(self.env._("Invalid outcome."))
        if self.state != "pending":
            raise UserError(self.env._("This action was already reported."))
        if not (self._is_iso_admin() or self.env.user == self.user_id):
            raise AccessError(self.env._("Only the responsible can report this action."))
        comment = comment if comment is not None else self.implementation_comment
        if not (comment or "").strip():
            raise ValidationError(self.env._("The implementation report is required."))
        self.sudo().with_context(iso_transition=True).write(
            {"state": state, "implementation_comment": comment, "execution_date": fields.Datetime.now()},
        )
        self.sudo().activity_feedback(["mail.mail_activity_data_todo"])
        self.finding_id._after_action_executed()
        return True

    def action_open_special_release(self):
        """Go to the special release behind this action (see `iso.finding.action_open_special_release`)."""
        self.ensure_one()
        return self.finding_id.action_open_special_release()

    def action_finish(self):
        """Report the action as finished (see `action_execute`)."""
        return self.action_execute("finished")

    def action_cancel_action(self):
        """Report the action as cancelled (see `action_execute`)."""
        return self.action_execute("cancelled")

    def action_reject(self):
        """Report the action as rejected (see `action_execute`)."""
        return self.action_execute("rejected")

    def action_verify(self, ok, comment=None):
        """The finding owner verifies a finished action's effectiveness."""
        self.ensure_one()
        finding = self.finding_id
        if not (self._is_iso_admin() or self.env.user == finding.owner_id):
            raise AccessError(self.env._("Only the finding owner can verify actions."))
        if self.state != "finished" or self.verification_state != "unverified":
            raise UserError(self.env._("Only finished, unverified actions can be verified."))
        self.sudo().with_context(iso_transition=True).write(
            {
                "verification_state": "ok" if ok else "nok",
                "verification_comment": comment if comment is not None else self.verification_comment,
                "verification_date": fields.Datetime.now(),
            },
        )
        finding._after_action_verified()
        return True

    def action_verify_ok(self):
        """The owner verifies the action as effective (see `action_verify`)."""
        return self.action_verify(True)

    def action_verify_nok(self):
        """The owner verifies the action as not effective (see `action_verify`)."""
        return self.action_verify(False)
