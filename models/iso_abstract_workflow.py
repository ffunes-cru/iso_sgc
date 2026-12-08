from odoo import models
from odoo.exceptions import AccessError


class IsoWorkflowMixin(models.AbstractModel):
    """Helpers shared by every ISO workflow model.

    The convention of the whole module: *state-like fields are never written directly*. Workflow methods
    (`action_*`) validate who may act and in which state, then write through `_transition`, which marks the
    write as trusted (`iso_transition` context key) and runs it with elevated rights. `write()` overrides
    reject protected fields unless the write is trusted or comes from an administrator.
    """

    _name = "iso.workflow.mixin"
    _description = "ISO workflow helpers"

    def _is_iso_admin(self):
        """True for members of *ISO SGC / Administrator* (Odoo system administrators are members)."""
        return self.env.user.has_group("iso_sgc.group_iso_admin")

    def _transition(self, vals):
        """Write `vals` as the workflow does: trusted and with elevated rights (the caller already checked)."""
        return self.sudo().with_context(iso_transition=True).write(vals)

    def _iso_reachable(self, user):
        """Whether a notification can get to `user`: mail needs an address, the Odoo inbox does not."""
        return bool(user) and (user.notification_type == "inbox" or bool(user.partner_id.email))

    def _iso_mail(self, template, user):
        """Notify `user` with the mail `template` (xmlid without the module) of each record.

        It goes through Odoo's standard notifications: by mail or to the Odoo inbox, as each person chose in
        their preferences (mail unless they change it). Nobody is told about what they did themselves, and
        a person who gets mails but has no address is skipped. Mails are only queued: sending them needs an
        outgoing mail server, and its absence never blocks the workflow.

        @param user The person to notify. The template is rendered in the language its `lang` says.
        """
        self._iso_notify(template, user, skip=self.env.user)

    def _iso_notify(self, template, user, skip=None):
        """Same as `_iso_mail`, telling also the person who acts unless they are `skip`."""
        template = self.env.ref(f"iso_sgc.{template}", raise_if_not_found=False)
        if not template or user == skip or not self._iso_reachable(user):
            return
        if self.env.context.get("iso_import"):  # a spreadsheet import would send hundreds of mails
            return
        template = template.sudo()
        subjects = template._render_field("subject", self.ids, compute_lang=True)
        bodies = template._render_field("body_html", self.ids, compute_lang=True)
        # Through `mail.thread` itself, because not every workflow model has a chatter.
        Thread = self.env["mail.thread"].sudo()
        for rec in self:
            Thread.message_notify(
                model=rec._name, res_id=rec.id,
                partner_ids=user.partner_id.ids, subject=subjects[rec.id], body=bodies[rec.id],
                email_layout_xmlid="mail.mail_notification_light", force_send=False,
                # The owner who records their own finding still gets the confirmation.
                notify_author=True,
            )

    def _schedule_todo_quietly(self, **kwargs):
        """Schedule a to-do without Odoo's generic "assigned to you" mail, for the tasks that send their own."""
        return self.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
            "mail.mail_activity_data_todo", **kwargs,
        )

    def _check_protected(self, vals, protected):
        """Raise unless the write is trusted (workflow method) or done by an administrator."""
        if (
            set(protected) & set(vals)
            and not self.env.context.get("iso_transition")
            and not self._is_iso_admin()
        ):
            raise AccessError(self.env._("Workflow fields can only be changed through the workflow buttons."))
