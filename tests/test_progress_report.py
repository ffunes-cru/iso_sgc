from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "iso_sgc")
class TestProgressReport(TransactionCase):
    """Printable progress of a planning, and sending it by mail."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        def mkuser(login, group):
            return cls.env["res.users"].with_context(no_reset_password=True).create(
                {"name": login, "login": login, "email": f"{login}@example.com",
                 "group_ids": [(6, 0, cls.env.ref(group).ids)]},
            )

        cls.admin = mkuser("prog_admin", "iso_sgc.group_iso_admin")
        cls.auditor = mkuser("prog_auditor", "iso_sgc.group_iso_user")
        cls.today = fields.Date.context_today(cls.env["iso.calendar"])
        wiz = cls.env["iso.calendar.wizard"].with_user(cls.admin).create({"year": cls.today.year + 1})  # routine tasks are not due yet
        wiz.audit_line_ids.user_id = cls.auditor
        wiz.activity_line_ids.user_id = cls.auditor
        wiz.audit_line_ids[1:].unlink()  # one process is enough
        wiz.activity_line_ids[2:].unlink()
        wiz.write({"date_t1": cls.today - timedelta(days=30), "date_t2": cls.today - timedelta(days=5),
                   "date_t3": cls.today + timedelta(days=30), "date_t4": cls.today + timedelta(days=90)})
        cls.calendar = cls.env["iso.calendar"].browse(wiz.action_create()["res_id"])
        cls.audits = cls.calendar.task_ids.filtered("is_audit").sorted("label")
        t1 = cls.audits[0].with_user(cls.auditor)
        t1.write({"comments": "Conclusión", "audited_personnel": "Sector"})
        cls.env["iso.audit.line"].with_user(cls.auditor).create(
            [{"task_id": t1.id, "kind": "opportunity", "text": "o"}, {"task_id": t1.id, "kind": "minor", "text": "m"}],
        )
        t1.action_finish()
        cls.audits[2].with_user(cls.auditor).action_start()

    def test_figures(self):
        data = self.calendar.with_user(self.admin)._progress_data()
        self.assertEqual((data["total"], data["done"], data["in_progress"], data["not_started"]), (6, 1, 1, 4))
        self.assertEqual(data["overdue"], 1, "T2 is past its date and not finished")
        self.assertEqual(data["percent"], 17)
        self.assertEqual(data["quarters"], ["T1", "T2", "T3", "T4"])
        (row,) = data["audit_rows"]
        self.assertEqual(row["process"], self.audits.audit_process_id.name)
        self.assertEqual([c["status"] for c in row["cells"]], ["Done", "Overdue", "In progress", "Not started"])
        self.assertEqual((data["opportunities"], data["minor"], data["major"], data["findings"]), (1, 1, 0, 0))
        self.assertEqual(len(data["routine"]), 2)

    def test_a_process_without_a_quarter_shows_a_gap(self):
        self.audits[3].with_user(self.admin).unlink()
        (row,) = self.calendar.with_user(self.admin)._progress_data()["audit_rows"]
        self.assertIsNone(row["cells"][3])

    def test_the_report_renders(self):
        report = self.env.ref("iso_sgc.action_report_iso_calendar_progress")
        html = report.with_user(self.admin)._render_qweb_html(report.report_name, self.calendar.ids)[0].decode()
        for expected in (self.calendar.name, "Internal audits", "Routine activities", ">17</span> %", "Overdue",
                         self.audits.audit_process_id.name):
            self.assertIn(expected, html)

    def test_only_administrators_print_or_send_it(self):
        calendar = self.calendar.with_user(self.auditor)
        for method in ("action_print_progress", "action_send_progress", "_progress_data"):
            with self.assertRaises(AccessError):
                getattr(calendar, method)()
        self.assertEqual(self.calendar.with_user(self.admin).action_print_progress()["type"], "ir.actions.report")

    def test_sending_opens_the_composer_with_the_report_attached(self):
        act = self.calendar.with_user(self.admin).action_send_progress()
        self.assertEqual(act["res_model"], "mail.compose.message")
        template = self.env["mail.template"].browse(act["context"]["default_template_id"])
        self.assertEqual(template.report_template_ids, self.env.ref("iso_sgc.action_report_iso_calendar_progress"))
        self.assertEqual(act["context"]["default_res_ids"], self.calendar.ids)
        # The composer proposes the subject and the body of the template for this planning.
        composer = self.env["mail.compose.message"].with_user(self.admin).with_context(**act["context"]).create({})
        self.assertEqual(composer.subject, f"Progress of {self.calendar.name}")
        self.assertIn("1 of 6 tasks are finished", composer.body.replace("</t>", "").replace("<t>", ""))
