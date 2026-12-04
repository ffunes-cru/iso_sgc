from odoo import fields, models


class IsoSpecialReleaseActionWizard(models.TransientModel):
    """Dialog to add an action (a background finding) to a special release in draft."""
    _name = "iso.special.release.action.wizard"
    _description = "Add an action to a special release"

    release_id = fields.Many2one("iso.special.release", required=True, help="Special release the action is for.")
    description = fields.Text(required=True, help="What has to be done.")
    user_id = fields.Many2one("res.users", "Responsible", required=True, help="Who has to do it.")
    date_deadline = fields.Date("Deadline", required=True, help="Date by which it has to be done.")

    def action_confirm(self):
        """Create the finding and its action for the release."""
        self.ensure_one()
        self.release_id.action_add_linked_action(self.description, self.user_id, self.date_deadline)
        return {"type": "ir.actions.act_window_close"}
