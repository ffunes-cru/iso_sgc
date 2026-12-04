from datetime import timedelta

from odoo import fields
from odoo.tests import TransactionCase, tagged

from .common import finding_options


@tagged("post_install", "-at_install", "iso_sgc")
class TestMails(TransactionCase):
    """Mails of the findings: the owner gets a confirmation, and whoever is assigned something is told once."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group = cls.env.ref("iso_sgc.group_iso_user")

        def mkuser(login, email=True):
            return cls.env["res.users"].with_context(no_reset_password=True).create(
                {
                    "name": login, "login": login, "email": f"{login}@example.com" if email else False,
                    "group_ids": [(6, 0, group.ids)],
                },
            )

        cls.owner, cls.analyst, cls.other, cls.resp = (mkuser(f"mail_{n}") for n in ("owner", "analyst", "other", "resp"))
        cls.no_email = mkuser("mail_noaddr", email=False)
        cls.tomorrow = fields.Date.context_today(cls.env["iso.finding"]) + timedelta(days=1)

    # ------------------------------------------------------------ helpers
    def _finding(self, user=None, **kw):
        vals = {**finding_options(self.env), "description": "d", "owner_id": self.owner.id,
                "analysis_user_id": self.analyst.id, **kw}
        return self.env["iso.finding"].with_user(user or self.owner).create(vals)

    def _mails(self, record):
        """Queued mails about `record`, as (recipient, subject)."""
        mails = self.env["mail.mail"].sudo().search([("model", "=", record._name), ("res_id", "=", record.id)])
        return sorted((m.recipient_ids.name, m.subject) for m in mails)

    def _ready_for_actions(self, finding):
        finding.with_user(self.analyst).analysis_summary = "causa"
        finding.with_user(self.analyst).action_save_analysis()

    def _action(self, finding, user, **kw):
        return self.env["iso.finding.action"].with_user(self.analyst).create(
            {"finding_id": finding.id, "name": "Hacer", "user_id": user.id, "date_deadline": self.tomorrow, **kw},
        )

    # ------------------------------------------------------------ finding recorded
    def test_owner_gets_the_confirmation_and_the_analyst_the_assignment(self):
        f = self._finding()
        self.assertEqual(
            self._mails(f),
            [
                (self.analyst.name, f"You were assigned the cause analysis of {f.name}"),
                (self.owner.name, f"Finding {f.name} was recorded"),
            ],
        )
        body = self.env["mail.mail"].sudo().search([("res_id", "=", f.id), ("model", "=", "iso.finding")]).mapped("body_html")
        self.assertTrue(all(f.name in b and "/mail/view" in b for b in body), "each mail names the finding and links to it")

    def test_owner_is_told_when_somebody_else_records_it(self):
        f = self._finding(user=self.other)
        self.assertIn((self.owner.name, f"Finding {f.name} was recorded"), self._mails(f))

    def test_an_improvement_has_no_analysis_mail(self):
        f = self._finding(category="improvement", analysis_user_id=False, type_id=False, process_id=False)
        self.assertEqual(self._mails(f), [(self.owner.name, f"Finding {f.name} was recorded")])

    def test_nobody_is_told_what_they_assigned_to_themselves(self):
        f = self._finding(analysis_user_id=self.owner.id)
        self.assertEqual(self._mails(f), [(self.owner.name, f"Finding {f.name} was recorded")])

    # ------------------------------------------------------------ analyst
    def test_saving_again_does_not_repeat_the_mail(self):
        f = self._finding()
        before = self._mails(f)
        f.with_user(self.owner).write({"analysis_user_id": self.analyst.id, "analysis_deadline": self.tomorrow})
        f.with_user(self.owner).write({"finding_date": self.tomorrow})
        self.assertEqual(self._mails(f), before)

    def test_a_new_analyst_is_told_and_the_previous_one_is_not(self):
        f = self._finding()
        f.with_user(self.owner).analysis_user_id = self.other
        subject = f"You were assigned the cause analysis of {f.name}"
        self.assertEqual(
            [m for m in self._mails(f) if m[1] == subject], [(self.analyst.name, subject), (self.other.name, subject)],
        )

    # ------------------------------------------------------------ actions
    def test_action_responsible_is_told_once_and_again_only_if_it_changes(self):
        f = self._finding()
        self._ready_for_actions(f)
        a = self._action(f, self.resp)
        subject = f"You were assigned an action of {f.name}"
        self.assertEqual(self._mails(a), [(self.resp.name, subject)])
        a.with_user(self.analyst).write({"date_deadline": self.tomorrow + timedelta(days=3), "user_id": self.resp.id})
        self.assertEqual(self._mails(a), [(self.resp.name, subject)], "a new deadline for the same person sends nothing")
        a.with_user(self.analyst).user_id = self.other
        self.assertEqual(self._mails(a), [(self.other.name, subject), (self.resp.name, subject)])

    def test_a_person_without_address_does_not_block_the_workflow(self):
        f = self._finding(analysis_user_id=self.no_email.id)
        self.assertEqual(self._mails(f), [(self.owner.name, f"Finding {f.name} was recorded")])
        self.assertEqual(f.activity_ids.user_id, self.no_email, "the to-do is still scheduled")

    # ------------------------------------------------------------ background findings
    def test_background_findings_only_tell_the_action_responsible(self):
        """A change request or special release raises a finding by itself: nobody loaded it by hand."""
        f = self.env["iso.finding"].with_user(self.owner)._create_with_action(
            {**finding_options(self.env), "description": "d", "owner_id": self.owner.id,
             "analysis_user_id": self.owner.id},
            "Hacer", self.resp, self.tomorrow,
        )
        self.assertEqual(self._mails(f), [])
        self.assertEqual(self._mails(f.action_ids), [(self.resp.name, f"You were assigned an action of {f.name}")])

    def test_mails_are_written_in_the_language_of_the_recipient(self):
        self.env["res.lang"]._activate_lang("es_AR")
        self.env["ir.module.module"]._load_module_terms(["iso_sgc"], ["es_AR"], overwrite=True)
        self.owner.lang = "es_AR"
        f = self._finding()
        self.assertIn((self.owner.name, f"Se registró el hallazgo {f.name}"), self._mails(f))
