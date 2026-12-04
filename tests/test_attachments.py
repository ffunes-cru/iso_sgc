import base64
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged

from .common import finding_options


@tagged("post_install", "-at_install", "iso_sgc")
class TestAttachments(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group = cls.env.ref("iso_sgc.group_iso_user")

        def mkuser(login):
            return cls.env["res.users"].with_context(no_reset_password=True).create(
                {"name": login, "login": login, "email": f"{login}@example.com", "group_ids": [(6, 0, group.ids)]},
            )

        cls.owner = mkuser("att_owner")
        cls.analyst = mkuser("att_analyst")
        cls.finding = cls.env["iso.finding"].with_user(cls.owner).create(
            {
                **finding_options(cls.env),
                "description": "Falta registro",
                "owner_id": cls.owner.id,
                "analysis_user_id": cls.analyst.id,
                "analysis_deadline": fields.Date.context_today(cls.env["iso.finding"]) + timedelta(days=1),
            },
        )

    def _attach(self, record, name="evidencia.txt"):
        return self.env["ir.attachment"].create(
            {"name": name, "datas": base64.b64encode(b"x"), "res_model": record._name, "res_id": record.id},
        )

    def test_count_and_action_follow_the_record(self):
        self.assertEqual(self.finding.attachment_count, 0)
        self._attach(self.finding)
        self._attach(self.finding, "otro.txt")
        self.finding.invalidate_recordset(["attachment_count"])  # as when the form is reloaded
        self.assertEqual(self.finding.attachment_count, 2)
        action = self.finding.action_view_attachments()
        self.assertEqual(action["context"], {"default_res_model": "iso.finding", "default_res_id": self.finding.id})
        self.assertEqual(sorted(self.env["ir.attachment"].search(action["domain"]).mapped("name")), ["evidencia.txt", "otro.txt"])

    def test_links_accept_only_web_addresses(self):
        self.finding.write({"sheet_url": "https://docs.google.com/spreadsheets/d/abc", "diagram_url": "http://x.io/d"})
        for field in ("sheet_url", "diagram_url"):
            with self.assertRaises(ValidationError):
                self.finding.write({field: "javascript:alert(1)"})

    def test_actions_have_the_same_panel(self):
        self.finding._transition({"state": "pending_action"})
        act = self.env["iso.finding.action"].with_user(self.analyst).create(
            {
                "finding_id": self.finding.id,
                "name": "Hacer algo",
                "user_id": self.owner.id,
                "date_deadline": fields.Date.context_today(self.finding) + timedelta(days=1),
                "sheet_url": "https://example.com/hoja",
            },
        )
        self._attach(act)
        act.invalidate_recordset(["attachment_count"])
        self.assertEqual(act.attachment_count, 1)
