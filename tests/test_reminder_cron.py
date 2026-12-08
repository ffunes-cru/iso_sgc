from datetime import timedelta

from freezegun import freeze_time

from odoo import fields
from odoo.tests import TransactionCase, tagged

from .common import finding_options


@tagged("post_install", "-at_install", "iso_sgc")
class TestReminderCron(TransactionCase):
    """The daily job mails each responsible on the milestones of the deadline, and never twice."""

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

        cls.owner, cls.analyst, cls.resp = (mkuser(f"rem_{n}") for n in ("owner", "analyst", "resp"))
        cls.no_email = mkuser("rem_noaddr", email=False)
        cls.today = fields.Date.context_today(cls.env["iso.finding"])
        cls.Reminder = cls.env["iso.reminder"]

    # ------------------------------------------------------------ helpers
    def _finding(self, deadline=None, **kw):
        vals = {**finding_options(self.env), "description": "d", "owner_id": self.owner.id,
                "analysis_user_id": self.analyst.id, "analysis_deadline": deadline, **kw}
        return self.env["iso.finding"].with_user(self.owner).create(vals)

    def _action(self, days, user=None):
        """An open action whose deadline is `days` from today (negative: overdue)."""
        f = self._finding()
        f.with_user(self.analyst).analysis_summary = "causa"
        f.with_user(self.analyst).action_save_analysis()
        action = self.env["iso.finding.action"].with_user(self.analyst).create(
            {"finding_id": f.id, "name": "Hacer", "user_id": (user or self.resp).id,
             "date_deadline": self.today + timedelta(days=1)},
        )
        action.sudo().date_deadline = self.today + timedelta(days=days)
        return action

    def _task(self, days, **kw):
        calendar = self.env["iso.calendar"].create({"name": "Plan", "year": self.today.year})
        return self.env["iso.calendar.task"].create(
            {"calendar_id": calendar.id, "name": "Revisión", "user_id": self.resp.id,
             "date_deadline": self.today + timedelta(days=days), **kw},
        )

    def _reminders(self, record):
        """Queued reminder mails about `record`, as (recipient, subject)."""
        mails = self.env["mail.mail"].sudo().search(
            [("model", "=", record._name), ("res_id", "=", record.id), ("subject", "like", "Reminder:")],
        )
        return [(m.recipient_ids.name, m.subject) for m in mails]

    def _milestones(self, record):
        return self.Reminder.search([("res_model", "=", record._name), ("res_id", "=", record.id)]).mapped("milestone")

    # ------------------------------------------------------------ what is reminded
    def test_action_is_reminded_three_days_before(self):
        a = self._action(3)
        self.Reminder._cron_send()
        self.assertEqual(
            self._reminders(a), [(self.resp.name, f"Reminder: your action of {a.finding_id.name} is due in 3 days")],
        )
        self.assertEqual(self._milestones(a), ["pre_3"])

    def test_analysis_and_task_are_reminded_too(self):
        f = self._finding(deadline=self.today)
        t = self._task(30)
        self.Reminder._cron_send()
        self.assertEqual(
            self._reminders(f), [(self.analyst.name, f"Reminder: the cause analysis of {f.name} is due today")],
        )
        self.assertEqual(self._reminders(t), [(self.resp.name, "Reminder: the task Revisión is due in 30 days")])

    def test_nothing_between_milestones(self):
        a = self._action(10)
        self.Reminder._cron_send()
        self.assertFalse(self._reminders(a))
        self.assertFalse(self._milestones(a))

    def test_the_body_names_the_action_and_links_to_it(self):
        a = self._action(-7)
        self.Reminder._cron_send()
        mail = self.env["mail.mail"].sudo().search([("model", "=", a._name), ("res_id", "=", a.id)], order="id desc", limit=1)
        self.assertIn("is overdue by 7 days", mail.body_html)
        self.assertIn("Hacer", mail.body_html)
        self.assertIn("/mail/view", mail.body_html)

    # ------------------------------------------------------------ never twice
    def test_running_twice_the_same_day_sends_once(self):
        a = self._action(0)
        self.Reminder._cron_send()
        self.Reminder._cron_send()
        self.assertEqual(len(self._reminders(a)), 1)

    def test_the_month_window_sends_once(self):
        a = self._action(30)
        Action = self.env["iso.finding.action"]
        for day in range(3):  # 30, 29 and 28 days before
            Action._send_reminders(self.today + timedelta(days=day))
        self.assertEqual(self._milestones(a), ["pre_30"])

    def test_overdue_is_reminded_once_and_then_every_week(self):
        a = self._action(-2)
        Action = self.env["iso.finding.action"]
        for day in range(13):  # from 2 to 14 days overdue
            Action._send_reminders(self.today + timedelta(days=day))
        self.assertEqual(sorted(self._milestones(a)), ["overdue_initial", "overdue_week_1", "overdue_week_2"])

    def test_a_new_deadline_starts_over(self):
        a = self._action(0)
        self.Reminder._cron_send()
        a.sudo().date_deadline = self.today + timedelta(days=3)
        self.Reminder._cron_send()
        self.assertEqual(sorted(self._milestones(a)), ["day_of", "pre_3"])

    # ------------------------------------------------------------ who is left out
    def test_reported_actions_and_finished_tasks_are_left_alone(self):
        a = self._action(0)
        a.with_user(self.resp).action_execute("finished", "listo")
        t = self._task(0)
        t._transition({"state": "done"})
        self.Reminder._cron_send()
        self.assertFalse(self._reminders(a) + self._reminders(t))

    def test_analysis_already_done_is_left_alone(self):
        f = self._finding(deadline=self.today)
        f.with_user(self.analyst).analysis_summary = "causa"
        f.with_user(self.analyst).action_save_analysis()
        self.Reminder._cron_send()
        self.assertFalse(self._reminders(f))

    def test_without_address_nothing_is_recorded(self):
        """Once the person gets an address, the reminder is still owed."""
        a = self._action(0, user=self.no_email)
        self.Reminder._cron_send()
        self.assertFalse(self._milestones(a))
        self.no_email.email = "now@example.com"
        self.Reminder._cron_send()
        self.assertEqual(self._milestones(a), ["day_of"])

    # ------------------------------------------------------------ wording
    def test_wording(self):
        a = self._action(1)
        texts = []
        for days in (1, 0, -1, -14):
            with freeze_time(self.today + timedelta(days=1 - days)):
                a.invalidate_recordset()
                texts.append(a._reminder_text())
        self.assertEqual(
            texts, ["is due tomorrow", "is due today", "is overdue since yesterday", "is overdue by 14 days"],
        )

    def test_the_mail_is_written_in_the_language_of_the_person(self):
        self.env["res.lang"]._activate_lang("es_AR")
        self.env["ir.module.module"]._load_module_terms(["iso_sgc"], ["es_AR"])
        self.resp.lang = "es_AR"
        a = self._action(0)
        self.Reminder._cron_send()
        mail = self.env["mail.mail"].sudo().search([("model", "=", a._name), ("res_id", "=", a.id)], order="id desc", limit=1)
        self.assertEqual(mail.subject, f"Recordatorio: tu acción de {a.finding_id.name} vence hoy")
        self.assertIn("vence hoy", mail.body_html)
        self.assertIn("Fecha límite", mail.body_html)

    def test_who_prefers_odoo_is_reminded_in_the_inbox(self):
        self.no_email.notification_type = "inbox"
        a = self._action(0, user=self.no_email)
        self.Reminder._cron_send()
        self.assertEqual(self._reminders(a), [], "no mail for somebody who reads notifications in Odoo")
        inbox = self.env["mail.notification"].sudo().search(
            [("res_partner_id", "=", self.no_email.partner_id.id), ("notification_type", "=", "inbox"),
             ("mail_message_id.model", "=", a._name), ("mail_message_id.res_id", "=", a.id)],
        )
        self.assertIn(
            f"Reminder: your action of {a.finding_id.name} is due today", inbox.mapped("mail_message_id.subject"),
        )
        self.assertEqual(len(self._milestones(a)), 1, "and it is not sent again")

    # ------------------------------------------------------------ the job itself
    def test_the_scheduled_action_is_installed_and_daily(self):
        cron = self.env.ref("iso_sgc.cron_deadline_reminders")
        self.assertTrue(cron.active)
        self.assertEqual((cron.interval_number, cron.interval_type), (1, "days"))
        self.assertEqual(self.Reminder._reminder_models(), ["iso.calendar.task", "iso.finding", "iso.finding.action"])
