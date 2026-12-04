from datetime import timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from .common import finding_options


@tagged("post_install", "-at_install", "iso_sgc")
class TestEffectiveness(TransactionCase):
    """What happens once the owner verified every finished action: completed, a new round, or a decision."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group = cls.env.ref("iso_sgc.group_iso_user")

        def mkuser(login, groups=group):
            return cls.env["res.users"].with_context(no_reset_password=True).create(
                {"name": login, "login": login, "email": f"{login}@example.com", "group_ids": [(6, 0, groups.ids)]},
            )

        cls.owner, cls.analyst, cls.resp, cls.other = (mkuser(f"eff_{n}") for n in ("owner", "analyst", "resp", "other"))
        cls.admin = mkuser("eff_admin", cls.env.ref("iso_sgc.group_iso_admin"))
        cls.tomorrow = fields.Date.context_today(cls.env["iso.finding"]) + timedelta(days=1)

    # ------------------------------------------------------------ helpers
    def _finding(self, **kw):
        vals = {**finding_options(self.env), "description": "Falta registro", "owner_id": self.owner.id,
                "analysis_user_id": self.analyst.id, "analysis_deadline": self.tomorrow, **kw}
        return self.env["iso.finding"].with_user(self.owner).create(vals)

    def _plan(self, f, n=2):
        """Analysis (if needed) and `n` finished actions: the finding is left pending verification."""
        if f.state == "pending_analysis":
            f.with_user(self.analyst).analysis_summary = f"Causa de la ronda {f.cycle}"
            f.with_user(self.analyst).action_save_analysis()
        planner = f._planner()
        actions = self.env["iso.finding.action"].with_user(planner).create(
            [{"finding_id": f.id, "name": f"Acción {i}", "user_id": self.resp.id, "date_deadline": self.tomorrow}
             for i in range(n)],
        )
        for a in actions:
            a.with_user(self.resp).action_execute("finished", "hecho")
        self.assertEqual(f.state, "pending_verification")
        return actions

    def _verify(self, actions, results, who=None):
        for a, ok in zip(actions, results):
            a.with_user(who or self.owner).action_verify(ok, "comentario")

    def _todos(self, f):
        return f.activity_ids.mapped(lambda a: (a.user_id, a.summary))

    def _mails_to_owner(self, f):
        mails = self.env["mail.mail"].sudo().search([("model", "=", "iso.finding"), ("res_id", "=", f.id)])
        return [m.subject for m in mails if m.recipient_ids == self.owner.partner_id and m.subject.startswith("Finding") and "effectiveness" in m.subject]

    # ------------------------------------------------------------ all effective
    def test_all_effective_completes(self):
        f = self._finding()
        self._verify(self._plan(f), [True, True])
        self.assertEqual((f.state, f.is_verified, f.cycle), ("completed", True, 1))
        self.assertFalse(f.activity_ids)

    # ------------------------------------------------------------ none effective: a new round
    def test_none_effective_starts_again_and_keeps_the_history(self):
        f = self._finding()
        first = self._plan(f)
        self._verify(first, [False, False])
        self.assertEqual((f.state, f.cycle, f.is_verified), ("pending_analysis", 2, False))
        self.assertFalse(f.analysis_summary, "the analysis has to be written again")
        self.assertIn("Causa de la ronda 1", " ".join(f.message_ids.mapped("body")), "the previous analysis is kept")
        self.assertEqual(f.pending_user_ids, self.analyst)
        self.assertEqual(self._todos(f), [(self.analyst, f"Cause analysis for {f.name}")])
        self.assertEqual(first.mapped("verification_state"), ["nok", "nok"], "old actions are untouched")
        self.assertTrue(all(first.mapped("is_history")))

        # Second round: the old, not effective actions no longer count.
        second = self._plan(f, n=1)
        self.assertEqual((second.cycle, second.is_history), (2, False))
        self._verify(second, [True])
        self.assertEqual((f.state, f.is_verified), ("completed", True))
        self.assertEqual(len(f.action_ids), 3)

    def test_it_can_start_again_without_limit(self):
        f = self._finding()
        for expected in (2, 3, 4, 5):
            self._verify(self._plan(f, n=1), [False])
            self.assertEqual((f.state, f.cycle), ("pending_analysis", expected))

    def test_cancelled_actions_do_not_count_as_effective(self):
        f = self._finding()
        f.with_user(self.analyst).analysis_summary = "c"
        f.with_user(self.analyst).action_save_analysis()
        a1, a2 = self.env["iso.finding.action"].with_user(self.analyst).create(
            [{"finding_id": f.id, "name": n, "user_id": self.resp.id, "date_deadline": self.tomorrow} for n in "ab"],
        )
        a1.with_user(self.resp).action_execute("finished", "hecho")
        a2.with_user(self.resp).action_execute("cancelled", "sobra")
        a1.with_user(self.owner).action_verify(False, "no")
        self.assertEqual((f.state, f.cycle), ("pending_analysis", 2))

    def test_an_improvement_starts_again_at_the_actions(self):
        f = self._finding(category="improvement", analysis_user_id=False, type_id=False, process_id=False)
        self._verify(self._plan(f, n=1), [False])
        self.assertEqual((f.state, f.cycle), ("pending_action", 2))
        self.assertEqual(f.pending_user_ids, self.owner)

    # ------------------------------------------------------------ mixed: the owner decides
    def _mixed(self):
        f = self._finding()
        self._verify(self._plan(f), [True, False])
        return f

    def test_mixed_waits_for_the_owner(self):
        f = self._mixed()
        self.assertEqual((f.state, f.cycle, f.is_verified), ("pending_decision", 1, False))
        self.assertEqual(f.pending_user_ids, self.owner)
        self.assertEqual(self._todos(f), [(self.owner, f"Decide how {f.name} continues")])
        self.assertIn("decide", f.next_step)

    def test_only_the_owner_or_an_administrator_decides(self):
        f = self._mixed()
        for who in (self.analyst, self.resp, self.other):
            for method in ("action_open_linked_finding", "action_close_not_effective"):
                with self.assertRaises(AccessError):
                    getattr(f.with_user(who), method)()
        f.with_user(self.admin).action_close_not_effective()
        self.assertEqual(f.state, "cancelled")

    def test_decision_only_while_pending_decision(self):
        f = self._finding()
        for method in ("action_open_linked_finding", "action_close_not_effective"):
            with self.assertRaises(UserError):
                getattr(f.with_user(self.owner), method)()
        with self.assertRaises(AccessError):
            f.with_user(self.owner).write({"cycle": 7})

    def test_linked_finding_inherits_and_keeps_the_trace(self):
        f = self._mixed()
        act = f.with_user(self.owner).action_open_linked_finding()
        new = self.env["iso.finding"].browse(act["res_id"])
        self.assertEqual(f.state, "completed", "the effective actions are fulfilled")
        self.assertFalse(f.is_verified, "but not everything was effective")
        self.assertFalse(f.activity_ids)
        self.assertEqual((new.parent_finding_id, f.child_finding_ids), (f, new))
        self.assertIn(new.name, f.next_step)
        for field in ("company_id", "category", "origin_id", "type_id", "process_id", "description", "owner_id",
                      "analysis_user_id"):
            self.assertEqual(new[field], f[field], field)
        self.assertEqual((new.state, new.cycle), ("pending_analysis", 1))
        self.assertNotEqual(new.name, f.name)
        self.assertFalse(new.action_ids, "the new finding plans its own actions")
        self.assertEqual(self._todos(new), [(self.analyst, f"Cause analysis for {new.name}")])
        self.assertIn(new.name, " ".join(f.message_ids.mapped("body")))
        self.assertIn(f.name, " ".join(new.message_ids.mapped("body")))

    def test_closing_without_a_new_finding_cancels(self):
        f = self._mixed()
        f.with_user(self.owner).action_close_not_effective()
        self.assertEqual((f.state, f.is_verified), ("cancelled", False))
        self.assertFalse(f.activity_ids or f.child_finding_ids)

    # ------------------------------------------------------------ the owner is told
    def test_owner_is_told_the_outcome_when_somebody_else_records_it(self):
        for results in ([True, True], [False, False], [True, False]):
            f = self._finding()
            self._verify(self._plan(f), results, who=self.admin)
            self.assertEqual(
                self._mails_to_owner(f), [f"Finding {f.name}: the effectiveness of its actions was verified"], results,
            )
        own = self._finding()
        self._verify(self._plan(own), [True, False])
        self.assertEqual(self._mails_to_owner(own), [], "nobody is mailed about what they did themselves")

    def test_the_analyst_is_told_about_the_new_round(self):
        f = self._finding()
        self._verify(self._plan(f, n=1), [False])
        mails = self.env["mail.mail"].sudo().search([("model", "=", "iso.finding"), ("res_id", "=", f.id)])
        again = mails.filtered(lambda m: m.recipient_ids == self.analyst.partner_id)
        self.assertEqual(len(again), 2, "once when the finding was recorded and once for the new round")
