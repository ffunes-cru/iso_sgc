import logging
from datetime import timedelta

from odoo import api, fields, models

from odoo.addons.iso_sgc.tools.reminders import reminder_milestone

_logger = logging.getLogger(__name__)

# Sent reminders are kept this long: enough to never repeat a weekly "overdue" notice.
KEEP_DAYS = 730


class IsoReminderMixin(models.AbstractModel):
    """Deadline reminders by mail for a model that has a deadline and somebody responsible for it.

    The daily scheduled action (`iso.reminder._cron_send`) asks each model for its open records and mails the
    responsible on the milestones of `tools/reminders.py`: a month before, three days before, on the day and
    every week once overdue. `iso.reminder` remembers what was sent, so nothing is sent twice.
    """

    _name = "iso.reminder.mixin"
    _description = "ISO deadline reminders"

    # Set by each model: the deadline field, the field of the person to remind and the mail template.
    _reminder_deadline = "date_deadline"
    _reminder_user = "user_id"
    _reminder_template = None

    def _reminder_domain(self):
        """Domain of the records that are still waiting for somebody (the deadline is added by the caller)."""
        raise NotImplementedError

    def _reminder_days(self):
        """Days left until the deadline (negative once overdue)."""
        self.ensure_one()
        return (self[self._reminder_deadline] - fields.Date.context_today(self)).days

    def _reminder_text(self):
        """How close the deadline is, in the words of the mail and in the language it is rendered in."""
        days = self._reminder_days()
        if days > 1:
            return self.env._("is due in %s days", days)
        if days == 1:
            return self.env._("is due tomorrow")
        if days == 0:
            return self.env._("is due today")
        if days == -1:
            return self.env._("is overdue since yesterday")
        return self.env._("is overdue by %s days", -days)

    @api.model
    def _send_reminders(self, today=None):
        """Mail the reminders that are due today. Returns the records that were reminded."""
        today = today or fields.Date.context_today(self)
        Reminder = self.env["iso.reminder"].sudo()
        deadline, user = self._reminder_deadline, self._reminder_user
        # Nothing is due earlier than a month ahead.
        domain = [*self._reminder_domain(), (deadline, "!=", False), (deadline, "<=", today + timedelta(days=30))]
        records = self.sudo().search(domain)
        sent = Reminder.search([("res_model", "=", self._name), ("res_id", "in", records.ids)])
        # A new deadline starts over: what was sent for the previous one does not count.
        history = {}
        for r in sent:
            history.setdefault((r.res_id, r.deadline), set()).add(r.milestone)
        reminded = self.browse()
        for rec in records:
            done = history.get((rec.id, rec[deadline]), set())
            found = reminder_milestone(rec[deadline], today, bool(done))
            person = rec[user]
            if not found or found[0] in done or not rec._iso_reachable(person):
                continue
            rec._iso_notify(self._reminder_template, person)
            Reminder.create(
                {
                    "res_model": self._name, "res_id": rec.id, "deadline": rec[deadline],
                    "milestone": found[0], "user_id": person.id,
                },
            )
            reminded |= rec
        return reminded


class IsoReminder(models.Model):
    """A reminder that was already mailed: one per record, deadline and milestone."""

    _name = "iso.reminder"
    _description = "ISO deadline reminder sent"
    _order = "id desc"

    res_model = fields.Char("Document model", required=True, index=True, help="Model of the reminded record.")
    res_id = fields.Many2oneReference(
        "Document", model_field="res_model", required=True, index=True, help="Record the reminder was about.",
    )
    deadline = fields.Date(required=True, help="Deadline the record had when the reminder was sent.")
    milestone = fields.Char(
        required=True, help="Which reminder it was: a month before, three days before, on the day or overdue.",
    )
    user_id = fields.Many2one("res.users", "Sent to", ondelete="set null", help="Person who was reminded.")

    _milestone_unique = models.Constraint(
        "unique(res_model, res_id, deadline, milestone)", "This reminder was already sent.",
    )

    @api.model
    def _reminder_models(self):
        """Models that send deadline reminders."""
        return sorted(self.env.registry["iso.reminder.mixin"]._inherit_children)

    @api.model
    def _cron_send(self):
        """Scheduled action: send today's reminders of every model. One model failing does not stop the rest."""
        for name in self._reminder_models():
            try:
                with self.env.cr.savepoint():
                    reminded = self.env[name]._send_reminders()
                _logger.info("ISO reminders: %s sent for %s", len(reminded), name)
            except Exception:
                _logger.exception("ISO reminders failed for %s", name)

    @api.autovacuum
    def _gc_reminders(self):
        """Forget the reminders that are too old to matter."""
        self.search([("create_date", "<", fields.Datetime.now() - timedelta(days=KEEP_DAYS))]).unlink()
