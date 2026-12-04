import re

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)


class IsoAttachmentMixin(models.AbstractModel):
    """Files and links that support a record: attachments panel, Google Sheet link and diagram link.

    Attachments are the standard `ir.attachment` of the record, so who can open or add a file follows
    the record's own access rules. The links are plain URLs (no integration with Google).
    """

    _name = "iso.attachment.mixin"
    _description = "ISO attachments and links"

    sheet_url = fields.Char(
        "Google Sheet", help="Link to the spreadsheet that supports this record (Google Sheets, Excel online…).",
    )
    diagram_url = fields.Char(
        "Diagram", help="Link to a diagram of this record (diagrams.net, Lucidchart…). To keep a file, attach it.",
    )
    attachment_count = fields.Integer(
        "Attachments", compute="_compute_attachment_count",
        help="Number of files attached to this record.",
    )

    def _compute_attachment_count(self):
        data = self.env["ir.attachment"]._read_group(
            [("res_model", "=", self._name), ("res_id", "in", self.ids)], ["res_id"], ["__count"],
        )
        counts = dict(data)
        for rec in self:
            rec.attachment_count = counts.get(rec.id, 0)

    @api.constrains("sheet_url", "diagram_url")
    def _check_urls(self):
        for rec in self:
            for value in (rec.sheet_url, rec.diagram_url):
                if value and not URL_RE.match(value.strip()):
                    raise ValidationError(_("Links must start with http:// or https://."))

    def action_view_attachments(self):
        """Open the record's attachments; new files are added to this record."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Attachments"),
            "res_model": "ir.attachment",
            "view_mode": "kanban,list,form",
            "domain": [("res_model", "=", self._name), ("res_id", "=", self.id)],
            "context": {"default_res_model": self._name, "default_res_id": self.id},
        }
