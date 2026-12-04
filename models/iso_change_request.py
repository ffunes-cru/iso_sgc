from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.iso_sgc.tools.approvals import change_request_status_after_review

MISSIONS = [
    ("safety", "Safety and environment"),
    ("productivity", "Productivity"),
    ("quality", "Quality"),
    ("costs", "Costs"),
    ("other", "Other"),
]
DEFINITION_FIELDS = {
    "title", "company_id", "mission", "description", "objective", "current_situation", "proposed_situation",
    "impact_analysis", "review_deadline",
}
PROTECTED_FIELDS = {
    "state", "creator_id", "final_state", "final_date", "final_comments",
    "communication_sent", "communication_date", "communication_notes",
}


class IsoChangeArea(models.Model):
    """An area that reviews a change request, with its impact questionnaire (data, editable by admins)."""

    _name = "iso.change.area"
    _description = "ISO change request area"
    _order = "sequence, id"

    name = fields.Char(required=True, help="Name of the area that reviews change requests.")
    code = fields.Char(required=True, help="Internal code of the area; do not change it once it is in use.")
    sequence = fields.Integer(default=10, help="Order in the lists: lower numbers come first.")
    active = fields.Boolean(default=True, help="Archive an area to leave it out of the new change requests.")
    question_ids = fields.One2many(
        "iso.change.question", "area_id", "Questions",
        help="Questions the reviewer of this area answers. Requests already created keep their own copy.",
    )


class IsoChangeQuestion(models.Model):
    """A question of an area's impact questionnaire. It is a template: requests keep their own copy."""
    _name = "iso.change.question"
    _description = "ISO change request question"
    _order = "sequence, id"

    area_id = fields.Many2one(
        "iso.change.area", required=True, ondelete="cascade",
        help="Area whose questionnaire has this question.",
    )
    sequence = fields.Integer(default=10, help="Order in the questionnaire: lower numbers come first.")
    name = fields.Char("Question", required=True, help="Text of the question.")
    active = fields.Boolean(default=True, help="Archive a question to leave it out of the new change requests.")


class IsoChangeRequest(models.Model):
    """Change request (solicitud de cambio): definition -> sector reviews -> final approval -> communication.

    draft -> pending_review -> pending_approval -> approved | rejected   (any area rejection -> rejected)
    """

    _name = "iso.change.request"
    _description = "ISO change request"
    _inherit = ["mail.thread", "mail.activity.mixin", "iso.workflow.mixin"]
    _order = "id desc"
    _mail_post_access = "read"

    name = fields.Char(
        "Number", readonly=True, copy=False, default="New",
        help="Number of the change request, assigned automatically.",
    )
    title = fields.Char(required=True, tracking=True, help="Short name of the change.")
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda s: s.env.company, index=True,
        help="Company the change is for.",
    )
    mission = fields.Selection(MISSIONS, required=True, default="quality", help="Main purpose of the change.")
    description = fields.Text("Proposal", required=True, help="What is proposed to change.")
    objective = fields.Text(required=True, help="What the change is expected to achieve.")
    current_situation = fields.Text(required=True, help="How things are done today.")
    proposed_situation = fields.Text(required=True, help="How things would be done after the change.")
    impact_analysis = fields.Text(
        required=True,
        help="Expected impact of the change: risks, costs, people and processes affected.",
    )
    creator_id = fields.Many2one(
        "res.users", "Creator", required=True, default=lambda s: s.env.user, tracking=True,
        help="Who raised the request. Only this person edits it, and only in draft.",
    )
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("pending_review", "Sector review"),
            ("pending_approval", "Final approval"),
            ("approved", "Approved"),
            ("rejected", "Rejected"),
        ],
        default="draft",
        required=True,
        tracking=True,
        copy=False,
        index=True,
        group_expand="_expand_states",
        help="Stage of the request. It changes with the workflow buttons.",
    )
    review_deadline = fields.Date(
        "Review deadline",
        help="Deadline for the areas that have no deadline of their own.",
    )
    review_ids = fields.One2many(
        "iso.change.review", "request_id", "Sector reviews",
        help="One review per area. Tick the areas that have to review the change and choose who does it.",
    )
    # stage 3
    final_approver_id = fields.Many2one(
        "res.users", "Final approver", tracking=True,
        help="Who takes the final decision once every area approved.",
    )
    final_deadline = fields.Date("Final approval deadline", help="Date by which the final decision is expected.")
    final_state = fields.Selection(
        [("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")], copy=False, tracking=True,
        help="Final decision on the request.",
    )
    final_comments = fields.Text(copy=False, help="Comments of the final approver.")
    final_date = fields.Datetime(copy=False, help="When the final decision was taken.")
    # stage 4
    communication_sent = fields.Boolean(copy=False, help="The final decision was communicated to everybody involved.")
    communication_date = fields.Datetime(copy=False, help="When the decision was communicated.")
    communication_notes = fields.Text(copy=False, help="Who was told about the decision.")
    linked_finding_ids = fields.One2many(
        "iso.finding", "change_request_id", "Linked actions",
        help="Actions raised by the reviewers for this change.",
    )
    can_edit_definition = fields.Boolean(
        compute="_compute_permissions",
        help="The current user may edit the proposal.",
    )
    can_send_final = fields.Boolean(
        compute="_compute_permissions",
        help="The current user may choose the final approver.",
    )
    can_decide_final = fields.Boolean(
        compute="_compute_permissions",
        help="The current user may take the final decision.",
    )
    can_review = fields.Boolean(
        compute="_compute_permissions",
        help="The current user has an open review on this request.",
    )
    pending_review_count = fields.Integer(
        compute="_compute_pending_review_count",
        help="Number of areas that have not decided yet.",
    )

    next_step = fields.Char(
        "What's next", compute="_compute_next_step",
        help="Who has to do what for the request to move on.",
    )

    @api.depends("state", "final_state", "final_approver_id", "review_ids.state", "review_ids.applies", "review_ids.user_id")
    def _compute_next_step(self):
        for r in self:
            if r.state == "draft":
                r.next_step = self.env._("Complete the proposal, tick the areas that must review it, set the deadline and send it to review.")
            elif r.state == "pending_review":
                waiting = [
                    f"{v.area_id.name} ({v.user_id.name})" for v in r.review_ids.filtered(lambda v: v.applies and v.state == "pending")
                ]
                r.next_step = self.env._("Waiting for the review of: %s.", ", ".join(waiting))
            elif r.state == "pending_approval":
                if r.final_state == "pending":
                    r.next_step = self.env._("Waiting for the final decision of %s.", r.final_approver_id.name)
                else:
                    r.next_step = self.env._("All reviews are approved. %s has to choose the final approver.", r.creator_id.name)
            elif r.state == "approved":
                r.next_step = self.env._("Approved. The decision was communicated to everyone involved.")
            else:
                r.next_step = self.env._("Rejected.")

    # ---------------------------------------------------------------- helpers
    def _is_creator_or_admin(self):
        """True for the creator of the request and for administrators."""
        self.ensure_one()
        return self._is_iso_admin() or self.env.user == self.creator_id

    @api.model
    def _expand_states(self, states, domain=None, order=None):
        always = ("draft", "pending_review", "pending_approval")
        return [k for k, _label in self._fields["state"].selection if k in always or k in states]

    def action_open_my_review(self):
        """One click for a reviewer: open the questionnaire assigned to the current user."""
        self.ensure_one()
        mine = self.review_ids.filtered("can_decide")
        if not mine:
            raise UserError(self.env._("You have no open review on this request."))
        return {
            "type": "ir.actions.act_window", "res_model": "iso.change.review", "res_id": mine[0].id,
            "view_mode": "form", "target": "current",
        }

    @api.depends_context("uid")
    @api.depends("state", "creator_id", "final_state", "final_approver_id", "review_ids.state", "review_ids.user_id",
                 "review_ids.applies")
    def _compute_permissions(self):
        for r in self:
            mine = r._is_iso_admin() or self.env.user == r.creator_id
            r.can_edit_definition = r.state == "draft" and mine
            r.can_send_final = r.state == "pending_approval" and r.final_state in (False, "pending") and mine
            r.can_decide_final = (
                r.state == "pending_approval" and r.final_state == "pending" and self.env.user == r.final_approver_id
            )
            r.can_review = any(v.can_decide for v in r.review_ids)

    @api.depends("review_ids.state", "review_ids.applies")
    def _compute_pending_review_count(self):
        for r in self:
            r.pending_review_count = len(r.review_ids.filtered(lambda v: v.applies and v.state == "pending"))

    # ---------------------------------------------------------------- ORM
    @api.model_create_multi
    def create(self, vals_list):
        """Create the request and give it its own copy of every area's questionnaire."""
        for vals in vals_list:
            if vals.get("name", "New") == "New":
                vals["name"] = self.env["ir.sequence"].next_by_code("iso.change.request") or "New"
        requests = super().create(vals_list)
        areas = self.env["iso.change.area"].search([])
        for r in requests:
            # Each request keeps its own copy of the questions (later edits of the template never change history).
            r.sudo().write(
                {
                    "review_ids": [
                        (
                            0, 0,
                            {
                                "area_id": a.id,
                                "line_ids": [(0, 0, {"sequence": q.sequence, "name": q.name}) for q in a.question_ids],
                            },
                        )
                        for a in areas
                    ],
                },
            )
        return requests

    def write(self, vals):
        """Only the creator edits the definition, and only in draft; the final approver is set only at the final stage."""
        self._check_protected(vals, PROTECTED_FIELDS)
        if not self.env.context.get("iso_transition") and not self._is_iso_admin():
            if (DEFINITION_FIELDS | {"final_approver_id", "final_deadline"}) & set(vals):
                for r in self:
                    if not r._is_creator_or_admin():
                        raise AccessError(self.env._("Only the creator can edit this change request."))
                    if DEFINITION_FIELDS & set(vals) and r.state != "draft":
                        raise AccessError(self.env._("The definition can only be edited while the request is in draft."))
                    if {"final_approver_id", "final_deadline"} & set(vals) and not (
                        r.state == "pending_approval" and r.final_state in (False, "pending")
                    ):
                        raise AccessError(self.env._("The final approver can only be set at the final approval stage."))
        return super().write(vals)

    def unlink(self):
        """Delete the request (administrators) together with the actions raised for it."""
        self.check_access("unlink")  # before the cascade, which runs with elevated rights
        self.linked_finding_ids.sudo().unlink()
        return super().unlink()

    # ---------------------------------------------------------------- stage 1 -> 2
    def action_send_to_review(self):
        """Send the draft to review (creator or administrator).

        Needs at least one applicable area, a reviewer for each and the review deadline. Non-applicable areas are
        approved automatically; each reviewer gets a to-do.
        """
        for r in self:
            if r.state != "draft":
                raise UserError(self.env._("Only a draft can be sent to review."))
            if not r._is_creator_or_admin():
                raise AccessError(self.env._("Only the creator can send this request to review."))
            active = r.review_ids.filtered("applies")
            if not active:
                raise ValidationError(self.env._("Mark at least one area as applicable."))
            missing = active.filtered(lambda v: not v.user_id)
            if missing:
                raise ValidationError(
                    self.env._("Select the reviewer of: %s.", ", ".join(missing.mapped("area_id.name"))),
                )
            # Each area may have its own deadline; the general one fills in the areas that have none.
            if any(not (v.date_deadline or r.review_deadline) for v in active):
                raise ValidationError(self.env._("Set the review deadline."))
            for v in r.review_ids:
                if v.applies:
                    v._transition({"state": "pending", "date_deadline": v.date_deadline or r.review_deadline})
                else:
                    # Non-applicable areas are approved automatically (legacy).
                    v._transition({"state": "approved", "user_id": False, "date_deadline": False})
            r._transition({"state": "pending_review"})
            partners = active.user_id.partner_id
            r.sudo().message_subscribe(partner_ids=partners.ids)
            for v in active:
                r._schedule_todo_quietly(
                    date_deadline=v.date_deadline,
                    user_id=v.user_id.id,
                    summary=self.env._("Review %s for %s", v.area_id.name, r.name),
                )
                v._iso_mail("mail_template_change_review_assigned", v.user_id)
        return True

    # ---------------------------------------------------------------- stage 2 -> 3
    def _after_review_decision(self):
        """Re-derive the request state from the reviews: any rejection rejects, all approved moves to final approval."""
        self.ensure_one()
        new = change_request_status_after_review(
            self.state, [(v.applies, v.state) for v in self.review_ids],
        )
        if new == self.state:
            return
        self._transition({"state": new})
        if new == "rejected":
            self.sudo().message_post(
                body=self.env._("Change request %s was REJECTED during the sector review.", self.name),
                partner_ids=self.creator_id.partner_id.ids,
                subtype_xmlid="mail.mt_comment",
            )
        elif new == "pending_approval":
            self.sudo().message_post(
                body=self.env._("All sector reviews are approved. Assign the final approver for %s.", self.name),
                partner_ids=self.creator_id.partner_id.ids,
                subtype_xmlid="mail.mt_comment",
            )
            self.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=fields.Date.context_today(self),
                user_id=self.creator_id.id,
                summary=self.env._("Assign the final approver of %s", self.name),
            )

    def action_send_to_final_approval(self):
        """Notify the chosen final approver (creator or administrator)."""
        for r in self:
            if r.state != "pending_approval" or r.final_state not in (False, "pending"):
                raise UserError(self.env._("The request is not waiting for a final approver."))
            if not r._is_creator_or_admin():
                raise AccessError(self.env._("Only the creator can assign the final approver."))
            if not r.final_approver_id:
                raise ValidationError(self.env._("Select the final approver."))
            if not r.final_deadline:
                raise ValidationError(self.env._("Set the final approval deadline."))
            r.sudo().activity_unlink(["mail.mail_activity_data_todo"])
            r._transition({"final_state": "pending"})
            r.sudo().message_subscribe(partner_ids=r.final_approver_id.partner_id.ids)
            r.sudo().activity_schedule(
                "mail.mail_activity_data_todo",
                date_deadline=r.final_deadline,
                user_id=r.final_approver_id.id,
                summary=self.env._("Final approval of %s", r.name),
            )
        return True

    # ---------------------------------------------------------------- stage 3 -> 4
    def action_final_decision(self, approve, comments=None):
        """Record the final decision (only the assigned final approver).

        Approves or rejects the request and communicates the outcome to the creator, the approver and the reviewers.
        """
        self.ensure_one()
        if self.state != "pending_approval" or self.final_state != "pending":
            raise UserError(self.env._("This request is not waiting for the final decision."))
        if self.env.user != self.final_approver_id:
            raise AccessError(self.env._("Only the assigned final approver can decide."))
        comments = comments if comments is not None else self.final_comments
        self._transition(
            {
                "final_state": "approved" if approve else "rejected",
                "final_comments": comments,
                "final_date": fields.Datetime.now(),
                "state": "approved" if approve else "rejected",
            },
        )
        self.sudo().activity_feedback(["mail.mail_activity_data_todo"])
        # Stage 4: communicate the decision to everybody involved.
        involved = (self.creator_id | self.final_approver_id | self.review_ids.filtered("applies").user_id)
        label = self.env._("APPROVED") if approve else self.env._("REJECTED")
        self.sudo().message_post(
            body=Markup(self.env._("Final decision on %s (%s): %s. Final approver: %s.<br/>Comments: %s"))
            % (self.name, self.title, label, self.env.user.name, comments or self.env._("No comments.")),
            partner_ids=involved.partner_id.ids,
            subtype_xmlid="mail.mt_comment",
        )
        self._transition(
            {
                "communication_sent": True,
                "communication_date": fields.Datetime.now(),
                "communication_notes": self.env._(
                    "Notification sent to %s people: %s", len(involved), ", ".join(involved.mapped("name")),
                ),
            },
        )
        return True

    def action_final_approve(self):
        """Final approval (see `action_final_decision`)."""
        return self.action_final_decision(True)

    def action_final_reject(self):
        """Final rejection (see `action_final_decision`)."""
        return self.action_final_decision(False)


class IsoChangeReview(models.Model):
    """The review of one area of a change request: its questionnaire and the reviewer's decision."""
    _name = "iso.change.review"
    _inherit = ["iso.workflow.mixin"]
    _description = "ISO change request sector review"
    _order = "request_id, area_id"

    request_id = fields.Many2one(
        "iso.change.request", required=True, ondelete="cascade", index=True,
        help="Change request being reviewed.",
    )
    area_id = fields.Many2one("iso.change.area", required=True, help="Area that reviews the change.")
    applies = fields.Boolean("Applicable", help="Does this area have to review the change?")
    user_id = fields.Many2one(
        "res.users", "Reviewer",
        help="Who answers the questionnaire and approves or rejects for the area.",
    )
    date_deadline = fields.Date("Deadline", help="Date by which the area has to decide.")
    state = fields.Selection(
        [("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")],
        default="pending",
        required=True,
        copy=False,
        help="Decision of the area. It changes with the Approve and Reject buttons.",
    )
    comments = fields.Text(help="Comments of the reviewer for the creator of the request.")
    action_date = fields.Datetime(readonly=True, copy=False, help="When the area decided.")
    line_ids = fields.One2many(
        "iso.change.review.line", "review_id", "Questionnaire",
        help="Questions of the area. All of them must be answered to approve.",
    )
    request_state = fields.Selection(
        related="request_id.state", string="Request status",
        help="Stage of the change request.",
    )
    can_decide = fields.Boolean(
        compute="_compute_can_decide",
        help="The current user is the reviewer and the review is open.",
    )
    unanswered_count = fields.Integer(
        compute="_compute_progress",
        help="Questions still to answer before the review can be approved.",
    )
    action_missing_count = fields.Integer(
        compute="_compute_progress",
        help="Questions that require an action that has not been created yet.",
    )

    _area_unique = models.Constraint("unique(request_id, area_id)", "One review per area.")

    @api.depends("request_id.name", "area_id.name")
    def _compute_display_name(self):
        for v in self:
            v.display_name = f"{v.request_id.name} · {v.area_id.name}"

    @api.depends_context("uid")
    @api.depends("state", "applies", "user_id", "request_id.state")
    def _compute_can_decide(self):
        for v in self:
            v.can_decide = (
                v.request_id.state == "pending_review"
                and v.applies
                and v.state == "pending"
                and self.env.user == v.user_id
            )

    @api.depends("line_ids.applies", "line_ids.requires_action", "line_ids.finding_id")
    def _compute_progress(self):
        for v in self:
            v.unanswered_count = len(
                v.line_ids.filtered(lambda ln: not ln.applies or (ln.applies == "yes" and not ln.requires_action)),
            )
            v.action_missing_count = len(
                v.line_ids.filtered(lambda ln: ln.applies == "yes" and ln.requires_action == "yes" and not ln.finding_id),
            )

    def write(self, vals):
        """Reviews change only through the workflow; see `_check_edit_rights` for who may edit which field."""
        self._check_protected(vals, {"state", "action_date", "area_id", "request_id"})
        if not self.env.context.get("iso_transition"):
            self._check_edit_rights(set(vals))
        old = {v.id: v.user_id for v in self}
        res = super().write(vals)
        if "user_id" in vals and not self.env.context.get("iso_transition"):
            for v in self.filtered(lambda r: r.request_id.state == "pending_review" and r.state == "pending"):
                if old[v.id] != v.user_id:
                    v.request_id.sudo().activity_unlink(["mail.mail_activity_data_todo"], user_id=old[v.id].id)
                    v.request_id._schedule_todo_quietly(
                        date_deadline=v.date_deadline,
                        user_id=v.user_id.id,
                        summary=self.env._("Review %s for %s", v.area_id.name, v.request_id.name),
                    )
                    # Only the new reviewer is told.
                    v._iso_mail("mail_template_change_review_assigned", v.user_id)
        return res

    def _check_edit_rights(self, keys):
        """Who may change which field of a review (see docs/flujos.md, "Solicitud de cambio")."""
        if self._is_iso_admin():
            if "user_id" in keys:
                # Admin escape hatch (not in the legacy app): reassign the reviewer of an open review.
                for v in self:
                    state = v.request_id.state
                    if state not in ("draft", "pending_review") or (state != "draft" and v.state != "pending"):
                        raise UserError(self.env._("Only the reviewer of an open review can be reassigned."))
            return
        if {"applies", "user_id", "date_deadline"} & keys:
            for v in self:
                if v.request_id.state != "draft" or not v.request_id._is_creator_or_admin():
                    raise AccessError(self.env._("Areas, reviewers and deadlines can only be set by the creator, in draft."))
        if "comments" in keys:
            for v in self:
                if self.env.user != v.user_id or v.request_id.state != "pending_review" or v.state != "pending":
                    raise AccessError(self.env._("Only the assigned reviewer can comment while the review is open."))

    # ---------------------------------------------------------------- decisions
    def action_decide(self, approve, comments=None):
        """The assigned reviewer approves or rejects the review (not even an administrator can).

        Approving needs every question answered and an action created for each one that requires it.
        """
        self.ensure_one()
        req = self.request_id
        if req.state != "pending_review" or not self.applies or self.state != "pending":
            raise UserError(self.env._("This review is not open."))
        if self.env.user != self.user_id:
            raise AccessError(self.env._("Only the assigned reviewer can decide this review."))
        if approve:
            if any(not ln.applies for ln in self.line_ids):
                raise ValidationError(self.env._('Answer "Applies" for every question before approving.'))
            if any(ln.applies == "yes" and not ln.requires_action for ln in self.line_ids):
                raise ValidationError(self.env._('Answer "Requires action" for every applicable question before approving.'))
            if self.action_missing_count:
                raise ValidationError(
                    self.env._("Some questions require an action that has not been created yet. Create each one before approving."),
                )
        self._transition(
            {
                "state": "approved" if approve else "rejected",
                "comments": comments if comments is not None else self.comments,
                "action_date": fields.Datetime.now(),
            },
        )
        req.sudo().activity_feedback(["mail.mail_activity_data_todo"], user_id=self.user_id.id)
        req._after_review_decision()
        return True

    def action_approve(self):
        """Approve the review (see `action_decide`)."""
        return self.action_decide(True)

    def action_reject(self):
        """Reject the review (see `action_decide`)."""
        return self.action_decide(False)


class IsoChangeReviewLine(models.Model):
    """One questionnaire row: whether it applies, whether it requires an action, and the action raised for it."""
    _name = "iso.change.review.line"
    _inherit = ["iso.workflow.mixin"]
    _description = "ISO change request questionnaire line"
    _order = "review_id, sequence, id"

    review_id = fields.Many2one(
        "iso.change.review", required=True, ondelete="cascade", index=True,
        help="Review this question belongs to.",
    )
    sequence = fields.Integer(default=10, help="Order in the questionnaire.")
    name = fields.Char(
        "Question", required=True,
        help="Text of the question, copied from the area when the request was created.",
    )
    # Two-way answers without a default: an unanswered row stays empty, so a review cannot be approved unread.
    applies = fields.Selection(
        [("yes", "Yes"), ("no", "No")], string="Applies",
        help="Does this question apply to the change? It starts unanswered: the reviewer has to choose.",
    )
    requires_action = fields.Selection(
        [("yes", "Yes"), ("no", "No")], string="Requires action",
        help="For a question that applies: does it need an action? If so, create it from the row before approving.",
    )
    finding_id = fields.Many2one(
        "iso.finding", "Action", readonly=True, copy=False,
        help="Action created for this question.",
    )
    can_link = fields.Boolean(
        compute="_compute_can_link",
        help="The current user may create the action of this question.",
    )
    can_remove = fields.Boolean(
        compute="_compute_can_remove", help="The current user may remove the linked action (creator or administrator).",
    )

    @api.depends_context("uid")
    @api.depends("applies", "requires_action", "finding_id", "review_id.can_decide")
    def _compute_can_link(self):
        for ln in self:
            ln.can_link = bool(
                ln.id and ln.review_id.can_decide and ln.applies == "yes" and ln.requires_action == "yes" and not ln.finding_id,
            )

    @api.depends_context("uid")
    @api.depends("finding_id", "review_id.request_id.creator_id")
    def _compute_can_remove(self):
        for ln in self:
            ln.can_remove = bool(ln.finding_id) and ln.review_id.request_id._is_creator_or_admin()

    def write(self, vals):
        """Only the assigned reviewer answers, while the review is open; the answer is locked once an action is linked."""
        if not self.env.context.get("iso_transition") and not self._is_iso_admin():
            if {"name", "review_id", "sequence", "finding_id"} & set(vals):
                raise AccessError(self.env._("The questionnaire structure cannot be changed."))
            for ln in self:
                if not ln.review_id.can_decide:
                    raise AccessError(self.env._("Only the assigned reviewer can answer the questionnaire, while the review is open."))
                if ln.finding_id and {"applies", "requires_action"} & set(vals):
                    raise UserError(self.env._("Remove the linked action before changing this answer."))
        if "applies" in vals and vals["applies"] != "yes":
            vals = {**vals, "requires_action": False}
        return super().write(vals)

    def action_link_action(self, description, user, deadline):
        """The reviewer raises the action a question requires: a background finding + action."""
        self.ensure_one()
        review = self.review_id
        if not review.can_decide:
            raise AccessError(self.env._("Only the assigned reviewer can create actions, while the review is open."))
        if self.finding_id:
            raise UserError(self.env._("This question already has a linked action."))
        if not (self.applies == "yes" and self.requires_action == "yes"):
            raise UserError(self.env._('Only questions answered "Applies: Yes" and "Requires action: Yes" take an action.'))
        if not (description or "").strip():
            raise ValidationError(self.env._("The action description is required."))
        req = review.request_id
        finding = self.env["iso.finding"]._create_with_action(
            {
                "company_id": req.company_id.id,
                "finding_date": fields.Date.context_today(self),
                "origin_id": self.env["iso.finding"]._option("finding_origin_change_management"),
                "type_id": self.env["iso.finding"]._option("finding_type_procedure"),
                "process_id": self.env["iso.finding"]._option("finding_process_other"),
                "description": self.env._(
                    "Action linked to change request %s. Area: %s. Question: %s",
                    req.name, review.area_id.name, self.name,
                ),
                "owner_id": self.env.user.id,
                "analysis_user_id": self.env.user.id,
                "analysis_deadline": fields.Date.context_today(self),
                "change_request_id": req.id,
            },
            description, user, deadline,
        )
        self.sudo().with_context(iso_transition=True).write({"finding_id": finding.id})
        return finding

    def action_remove_action(self):
        """Creator or admin removes a linked action (deletes the background finding)."""
        for ln in self:
            req = ln.review_id.request_id
            if not req._is_creator_or_admin():
                raise AccessError(self.env._("Only the creator or an administrator can remove linked actions."))
            if ln.finding_id:
                finding = ln.finding_id
                ln.sudo().with_context(iso_transition=True).write({"finding_id": False})
                finding.sudo().unlink()
        return True


class IsoChangeLineActionWizard(models.TransientModel):
    """Dialog to create the action a questionnaire row requires."""
    _name = "iso.change.line.action.wizard"
    _description = "Create the action required by a change request question"

    line_id = fields.Many2one(
        "iso.change.review.line", required=True,
        help="Question of the questionnaire that requires the action.",
    )
    description = fields.Text(required=True, help="What has to be done.")
    user_id = fields.Many2one("res.users", "Responsible", required=True, help="Who has to do it.")
    date_deadline = fields.Date("Deadline", required=True, help="Date by which it has to be done.")

    def action_confirm(self):
        """Create the action (a background finding) for the questionnaire row."""
        self.ensure_one()
        self.line_id.action_link_action(self.description, self.user_id, self.date_deadline)
        return {"type": "ir.actions.act_window_close"}
