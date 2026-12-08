"""Property-based tests (Hypothesis): random sequences of what users do, with the module's invariants checked
after every step.

A normal test checks a path somebody thought of. Here Hypothesis builds many sequences across the four processes
(findings and actions, special releases, change requests, planning tasks) and, if one breaks an invariant, it
shrinks it to the shortest sequence that still breaks it and prints it.

Every operation is tried by somebody chosen by their role towards the record: usually the right person and
sometimes somebody else. With uniformly random users the chains (analysis -> actions -> verification…) would
almost never complete and the invariants would hold without testing anything; with roles the exploration reaches
every state and keeps checking that whoever must not do something is refused. A refused operation must leave
nothing changed.

The same sequences run the daily reminder job on days around the deadlines, and a second test feeds the
importer of the legacy app with made-up exports in every combination of states.

Hypothesis is not a dependency of the module: without it this test is skipped (the CI installs it and sets
ISO_REQUIRE_HYPOTHESIS=1, which makes its absence an error). Environment variables:

- ISO_HYPOTHESIS_EXAMPLES: number of sequences (default 90) and of exports for the importer (default 60).
- ISO_HYPOTHESIS_STATS=<file>: write there how many times each operation and transition happened.
- ISO_HYPOTHESIS_RANDOM=1: different sequences on every run. By default they are always the same, so the CI
  does not fail one day and pass the next.
"""
import json
import logging
import os
import tempfile
import unittest
from collections import Counter
from datetime import timedelta
from pathlib import Path

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.iso_sgc.tools.reminders import reminder_milestone

from . import test_migracion
from .common import finding_options

try:
    from hypothesis import HealthCheck, given, settings
    from hypothesis import strategies as st
    from hypothesis.stateful import (
        Bundle,
        RuleBasedStateMachine,
        invariant,
        multiple,
        rule,
        run_state_machine_as_test,
    )
except ImportError:
    st = None

_logger = logging.getLogger(__name__)

# State changes the module allows. Anything else seen during the exploration is a bug.
FINDING_TRANSITIONS = {
    ("pending_analysis", "pending_action"),
    ("pending_action", "pending_verification"), ("pending_action", "rejected"), ("pending_action", "cancelled"),
    ("pending_verification", "completed"), ("pending_verification", "pending_decision"),
    ("pending_verification", "pending_analysis"),  # no action was effective: a new round (corrective)
    ("pending_verification", "pending_action"),  # the same, for an improvement
    ("pending_decision", "completed"), ("pending_decision", "cancelled"),
}
RELEASE_TRANSITIONS = {
    ("draft", "pending_approval"), ("pending_approval", "approved"), ("pending_approval", "rejected"),
}
REQUEST_TRANSITIONS = {
    ("draft", "pending_review"), ("pending_review", "pending_approval"), ("pending_review", "rejected"),
    ("pending_approval", "approved"), ("pending_approval", "rejected"),
}
TASK_TRANSITIONS = {
    ("not_started", "in_progress"), ("not_started", "done"), ("in_progress", "done"), ("done", "in_progress"),
}
CLOSED_FINDING = ("completed", "cancelled", "rejected")
# What is reminded, said again here on purpose: a record somebody still has to do something about. The module has
# its own definition (`_reminder_domain`); if the two stop agreeing, the test fails.
STILL_WAITING = {
    "iso.finding": lambda f: f.state == "pending_analysis" and f.analysis_user_id,
    "iso.finding.action": lambda a: a.state == "pending" and a.finding_id.state == "pending_action",
    "iso.calendar.task": lambda t: t.state != "done",
}
REMINDER_MODELS = tuple(STILL_WAITING)
AREAS = ("calidad", "ingenieria", "comercial", "operaciones")

if st:
    # Who tries an operation; the first names are the people it belongs to.
    BY_OWNER = st.sampled_from(["owner", "owner", "owner", "admin", "analyst", "resp", "other"])
    BY_ANALYST = st.sampled_from(["analyst", "analyst", "analyst", "admin", "owner", "resp", "other"])
    BY_RESPONSIBLE = st.sampled_from(["resp", "resp", "resp", "admin", "owner", "analyst", "other"])
    BY_PLANNER = st.sampled_from(["analyst", "owner", "analyst", "owner", "admin", "resp", "other"])
    BY_SIGNER = st.sampled_from(["analyst", "resp", "other", "owner", "admin"])
    # Days the calendar moves before the reminder job runs again: the same day, the next ones, weeks later.
    DAYS_LATER = st.sampled_from([0, 0, 1, 1, 2, 3, 7])
    # Where a deadline is moved to, in days from the day of the reminder job: on a milestone or between two.
    NEW_DEADLINE = st.sampled_from([30, 29, 28, 10, 3, 3, 1, 0, 0, -1, -7, -14])


def _state_machine(case, stats):
    """Build the Hypothesis state machine over the users and data of the test case.

    @param case The TestProperties instance (users).
    @param stats Counter of operations done and refused and of transitions seen, to check afterwards that the
           exploration was not empty.
    """
    env = case.env
    users = {name: getattr(case, name) for name in ("owner", "analyst", "resp", "other", "admin")}
    today = fields.Date.context_today(env["iso.finding"])
    tomorrow = today + timedelta(days=1)
    todo = env.ref("mail.mail_activity_data_todo")
    # Area of a special release -> who signs it.
    signers = {"calidad": "analyst", "ingenieria": "resp", "comercial": "other", "operaciones": "owner"}

    class IsoSgc(RuleBasedStateMachine):
        findings = Bundle("findings")
        releases = Bundle("releases")
        requests = Bundle("requests")
        tasks = Bundle("tasks")

        def __init__(self):
            super().__init__()
            self.savepoint = env.cr.savepoint()  # every sequence is undone when it ends
            self.ids = {"iso.finding": [], "iso.special.release": [], "iso.change.request": [], "iso.calendar.task": []}
            self.last_state = {}
            self.reminder_day = 0  # days from today; it only moves forward, as the calendar does
            self.reminded = {}  # (model, id) -> (somebody was waiting, reminders sent so far)

        def teardown(self):
            self.savepoint.close(rollback=True)
            env.invalidate_all()

        # ------------------------------------------------------------ helpers
        def _as(self, actor, record):
            return record.with_user(users[actor])

        def _records(self, model):
            return env[model].sudo().browse(self.ids[model]).exists()

        def _snapshot(self):
            """Everything a refused operation must leave untouched."""
            env.flush_all()
            findings = self._records("iso.finding")
            releases = self._records("iso.special.release")
            requests = self._records("iso.change.request")
            return (
                [(f.id, f.state, f.cycle, f.analysis_summary) for f in findings],
                [(a.id, a.state, a.verification_state, a.cycle) for a in findings.action_ids],
                [(r.id, r.state, r.posventa_confirmed, tuple(r.approval_ids.mapped("state"))) for r in releases],
                [(r.id, r.state, r.final_state, tuple(r.review_ids.mapped("state"))) for r in requests],
                [(v.id, v.applies, v.requires_action) for v in requests.review_ids.line_ids],
                [(t.id, t.state) for t in self._records("iso.calendar.task")],
                len(env["iso.finding"].sudo().search([])),
            )

        def _try(self, operation, name, allowed):
            """Run `operation` in a savepoint. A business refusal (UserError and its subclasses) is fine and must
            change nothing; if it goes through, the person who did it must have been allowed to.

            @return What the operation returned (True if nothing), or None when it was refused.
            """
            before = self._snapshot()
            try:
                with env.cr.savepoint():
                    result = operation()
                    env.flush_all()
            except UserError as error:
                env.invalidate_all()
                stats[f"{name}: refused"] += 1
                if allowed and os.environ.get("ISO_HYPOTHESIS_DEBUG"):
                    stats[f"{name}: refused to the right person: {error}"] += 1
                assert self._snapshot() == before, f"{name} was refused but changed something"
                return None
            stats[f"{name}: done"] += 1
            assert allowed, f"{name} went through for somebody who must not do it"
            return result if result is not None else True

        # ------------------------------------------------------------ findings and actions
        @rule(target=findings, category=st.sampled_from(["corrective", "corrective", "improvement"]))
        def record_finding(self, category):
            vals = {**finding_options(env), "description": "d", "owner_id": users["owner"].id, "category": category}
            if category == "corrective":
                vals.update(analysis_user_id=users["analyst"].id, analysis_deadline=tomorrow)
            else:
                vals.update(type_id=False, process_id=False)
            finding = self._as("owner", env["iso.finding"]).create(vals)
            self.ids["iso.finding"].append(finding.id)
            return finding.id

        def save_analysis(self, finding, actor):
            f = self._as(actor, env["iso.finding"].browse(finding))

            def operation():
                f.analysis_summary = "causa"
                f.action_save_analysis()

            self._try(operation, "save analysis", allowed=actor in ("analyst", "admin"))

        def add_action(self, finding, actor):
            f = env["iso.finding"].sudo().browse(finding)
            planner = "owner" if f.category == "improvement" else "analyst"
            self._try(
                lambda: self._as(actor, env["iso.finding.action"]).create(
                    {"finding_id": finding, "name": "hacer", "user_id": users["resp"].id, "date_deadline": tomorrow},
                ),
                "add action", allowed=actor in (planner, "admin"),
            )

        def report_action(self, finding, outcome, actor):
            pending = env["iso.finding"].sudo().browse(finding).action_ids.filtered(lambda a: a.state == "pending")
            if pending:
                self._try(
                    lambda: self._as(actor, pending[0]).action_execute(outcome, "informe"),
                    f"report action as {outcome}", allowed=actor in ("resp", "admin"),
                )

        def verify_action(self, finding, effective, actor):
            f = env["iso.finding"].sudo().browse(finding)
            waiting = f._current_actions().filtered(lambda a: a.state == "finished" and a.verification_state == "unverified")
            if waiting:
                self._try(
                    lambda: self._as(actor, waiting[0]).action_verify(effective, "c"),
                    "verify as effective" if effective else "verify as not effective",
                    allowed=actor in ("owner", "admin"),
                )

        @rule(target=findings, finding=findings, open_new=st.booleans(), actor=BY_OWNER)
        def decide_mixed_result(self, finding, open_new, actor):
            f = self._as(actor, env["iso.finding"].browse(finding))
            if open_new:
                result = self._try(f.action_open_linked_finding, "open linked finding", allowed=actor in ("owner", "admin"))
                if result:
                    self.ids["iso.finding"].append(result["res_id"])
                    return result["res_id"]
            else:
                self._try(f.action_close_not_effective, "close without a new finding", allowed=actor in ("owner", "admin"))
            return multiple()

        def advance_finding(self, finding, steps, results, intruder):
            """Some steps of the normal path. At every step `intruder` tries first and then the person the step
            belongs to: random steps by random people almost never take a finding to its end, and almost never
            find somebody else standing in front of the right state either.
            """
            f = env["iso.finding"].sudo().browse(finding)
            for step in range(steps):
                if f.state == "pending_analysis":
                    self.save_analysis(finding, intruder)
                    self.save_analysis(finding, "analyst")
                elif f.state == "pending_action":
                    if f._current_actions().filtered(lambda a: a.state == "pending"):
                        self.report_action(finding, "finished", intruder)
                        self.report_action(finding, "finished", "resp")
                    else:
                        # Two actions in the even runs, so that a mixed result (one effective, one not) can happen.
                        self.add_action(finding, intruder)
                        for _action in range(1 + (steps % 2 == 0)):
                            self.add_action(finding, "owner" if f.category == "improvement" else "analyst")
                elif f.state == "pending_verification":
                    self.verify_action(finding, results[step], intruder)
                    self.verify_action(finding, results[step], "owner")
                elif f.state == "pending_decision" and intruder not in ("owner", "admin"):
                    self._try(self._as(intruder, f).action_close_not_effective, "close without a new finding", allowed=False)
                self.findings_are_consistent()

        @rule(
            finding=findings,
            operation=st.sampled_from(["advance", "advance", "advance", "analysis", "add", "report", "verify"]),
            actor=st.sampled_from(["owner", "analyst", "resp", "other", "admin"]),
            outcome=st.sampled_from(["finished", "finished", "cancelled", "rejected"]),
            steps=st.integers(1, 8),
            results=st.lists(st.sampled_from([True, True, True, False]), min_size=8, max_size=8),
        )
        def work_on_finding(self, finding, operation, actor, outcome, steps, results):
            """One rule for every operation on a finding: Hypothesis switches whole rules off in each sequence
            (swarm testing), so a rule per operation would leave most sequences unable to finish a finding."""
            if operation == "advance":
                self.advance_finding(finding, steps, results, actor)
            elif operation == "analysis":
                self.save_analysis(finding, actor)
            elif operation == "add":
                self.add_action(finding, actor)
            elif operation == "report":
                self.report_action(finding, outcome, actor)
            else:
                self.verify_action(finding, results[0], actor)

        # ------------------------------------------------------------ special releases
        @rule(target=releases, excluded=st.sets(st.sampled_from(["calidad", "ingenieria", "operaciones"]), max_size=2),
              with_action=st.sampled_from([True, True, False]))
        def draft_release(self, excluded, with_action):
            release = self._as("owner", env["iso.special.release"]).create(
                {"release_type": "raw_material", "deviation_description": "d", "client_impact": "i"},
            )
            for approval in self._as("owner", release.approval_ids):
                if approval.area in excluded:
                    approval.excluded = True
                else:
                    approval.user_id = users[signers[approval.area]]
            self._as("owner", release).posventa_user_id = users["resp"]
            if with_action:
                linked = self._as("owner", release).action_add_linked_action("reinspeccionar", users["resp"], tomorrow)
                self.ids["iso.finding"].append(linked.id)
            self.ids["iso.special.release"].append(release.id)
            return release.id

        def send_release(self, release, actor):
            r = self._as(actor, env["iso.special.release"].browse(release))
            self._try(r.action_send_for_approval, "send release", allowed=actor in ("owner", "admin"))

        def sign_release(self, release, area, approve, actor):
            row = env["iso.special.release"].sudo().browse(release).approval_ids.filtered(lambda a: a.area == area)
            self._try(
                lambda: self._as(actor, row).action_evaluate("approved" if approve else "rejected", "motivo"),
                f"sign release ({'approve' if approve else 'reject'})", allowed=actor in (signers[area], "admin"),
            )

        def confirm_posventa(self, release, actor):
            r = self._as(actor, env["iso.special.release"].browse(release))
            self._try(r.action_confirm_posventa, "confirm Posventa", allowed=actor in ("resp", "admin"))

        def advance_release(self, release, steps, intruder, approve):
            """Some steps of the normal path of a release: send it, the next signature, then Posventa. At every
            step `intruder` tries first (see `advance_finding`). With `approve` false, the next signature is a rejection."""
            r = env["iso.special.release"].sudo().browse(release)
            for _step in range(steps):
                if r.state == "draft":
                    self.send_release(release, intruder)
                    self.send_release(release, "owner")
                elif r.state == "pending_approval":
                    waiting = r.approval_ids.filtered(lambda a: not a.excluded and a.state == "pending")
                    if waiting:
                        area = waiting[0].area
                        self.sign_release(release, area, True, intruder if intruder != "admin" else "owner")
                        self.sign_release(release, area, approve, signers[area])
                    else:
                        self.confirm_posventa(release, intruder)
                        self.confirm_posventa(release, "resp")
                self.releases_are_consistent()
                self.findings_are_consistent()

        @rule(
            release=releases,
            operation=st.sampled_from(["advance", "advance", "send", "sign", "sign", "posventa"]),
            actor=st.sampled_from(["owner", "analyst", "resp", "other", "admin"]),
            area=st.sampled_from(AREAS),
            approve=st.booleans(),
            steps=st.integers(1, 6),
        )
        def work_on_release(self, release, operation, actor, area, approve, steps):
            """One rule for every operation on a special release (see `work_on_finding`)."""
            if operation == "advance":
                self.advance_release(release, steps, actor, approve)
            elif operation == "send":
                self.send_release(release, actor)
            elif operation == "sign":
                self.sign_release(release, area, approve, actor)
            else:
                self.confirm_posventa(release, actor)

        # ------------------------------------------------------------ change requests
        @rule(target=requests, both_areas=st.booleans())
        def draft_request(self, both_areas):
            request = self._as("owner", env["iso.change.request"]).create(
                {"title": "t", "description": "d", "objective": "o", "current_situation": "a",
                 "proposed_situation": "b", "impact_analysis": "i", "review_deadline": tomorrow},
            )
            reviewers = [("calidad", "analyst")] + ([("produccion", "resp")] if both_areas else [])
            for code, reviewer in reviewers:
                review = request.review_ids.filtered(lambda v, code=code: v.area_id.code == code)
                self._as("owner", review).write({"applies": True, "user_id": users[reviewer].id})
            self.ids["iso.change.request"].append(request.id)
            return request.id

        def send_request(self, request, actor):
            r = self._as(actor, env["iso.change.request"].browse(request))
            self._try(r.action_send_to_review, "send request to review", allowed=actor in ("owner", "admin"))

        def review_request(self, request, first, answer, approve, actor):
            reviews = env["iso.change.request"].sudo().browse(request).review_ids.filtered("applies")
            review = reviews[:1] if first else reviews[-1:]
            reviewer = next((name for name, user in users.items() if user == review.user_id), "other")
            who = reviewer if actor == "reviewer" else actor
            mine = who == reviewer  # not even an administrator decides for the reviewer

            def operation():
                if answer:
                    for line in self._as(who, review.line_ids):
                        line.applies = "no"
                (review.action_approve if approve else review.action_reject)()

            review = self._as(who, review)
            self._try(operation, f"review request ({'approve' if approve else 'reject'})", allowed=mine)

        def final_decision(self, request, approve, actor):
            r = env["iso.change.request"].browse(request)

            def operation():
                self._as(actor, r).write({"final_approver_id": users["other"].id, "final_deadline": tomorrow})
                self._as(actor, r).action_send_to_final_approval()
                self._as("other", r).action_final_decision(approve, "comentario")

            self._try(operation, f"final decision ({'approve' if approve else 'reject'})", allowed=actor in ("owner", "admin"))

        def advance_request(self, request, steps, approve, intruder):
            """Some steps of the normal path of a change request. At every step `intruder` tries first (see
            `advance_finding`)."""
            r = env["iso.change.request"].sudo().browse(request)
            for _step in range(steps):
                if r.state == "draft":
                    self.send_request(request, intruder)
                    self.send_request(request, "owner")
                elif r.state == "pending_review":
                    pending = r.review_ids.filtered(lambda v: v.applies and v.state == "pending")
                    first = pending[:1] == r.review_ids.filtered("applies")[:1]
                    # Not even an administrator decides for the reviewer; `review_request` knows who the reviewer is.
                    self.review_request(request, first, True, True, intruder)
                    self.review_request(request, first, True, True, "reviewer")
                elif r.state == "pending_approval":
                    self.final_decision(request, approve, intruder)
                    self.final_decision(request, approve, "owner")
                self.requests_are_consistent()

        @rule(
            request=requests,
            operation=st.sampled_from(["advance", "advance", "send", "review", "review", "final"]),
            actor=st.sampled_from(["owner", "reviewer", "reviewer", "other", "admin"]),
            first=st.booleans(),
            answer=st.booleans(),
            approve=st.sampled_from([True, True, False]),
            steps=st.integers(1, 4),
        )
        def work_on_request(self, request, operation, actor, first, answer, approve, steps):
            """One rule for every operation on a change request (see `work_on_finding`)."""
            if operation == "advance":
                self.advance_request(request, steps, approve, "other" if actor == "reviewer" else actor)
            elif operation == "review":
                self.review_request(request, first, answer, approve, actor)
            elif actor == "reviewer":
                return
            elif operation == "send":
                self.send_request(request, actor)
            else:
                self.final_decision(request, approve, actor)

        # ------------------------------------------------------------ planning tasks
        @rule(target=tasks, is_audit=st.booleans())
        def plan_task(self, is_audit):
            task = self._as("admin", env["iso.calendar.task"]).create(
                {"calendar_id": case.calendar.id, "name": "Auditoría Interna: X - T1" if is_audit else "Encuesta",
                 "user_id": users["resp"].id, "date_deadline": tomorrow, "is_audit": is_audit},
            )
            self.ids["iso.calendar.task"].append(task.id)
            return task.id

        @rule(task=tasks, operation=st.sampled_from(["advance", "advance", "start", "finish", "reopen"]),
              actor=st.sampled_from(["resp", "owner", "analyst", "other", "admin"]))
        def work_on_task(self, task, operation, actor):
            if operation == "advance":  # the normal path: the responsible finishes it
                operation, actor = "finish", "resp"
            t = self._as(actor, env["iso.calendar.task"].browse(task))
            allowed = actor in ("resp", "admin")

            def run():
                if operation == "finish":
                    t.write({"comments": "Conclusión", "audited_personnel": "Sector"})
                getattr(t, f"action_{operation}")()

            if operation == "reopen" and t.sudo().is_audit:
                allowed = actor == "admin"  # a finished audit is reopened only by administrators
            self._try(run, f"{operation} task", allowed=allowed)

        # ------------------------------------------------------------ deadline reminders
        def _waiting(self):
            """Records of this sequence that somebody still has to do something about, by model."""
            findings = self._records("iso.finding")
            records = {"iso.finding": findings, "iso.finding.action": findings.action_ids,
                       "iso.calendar.task": self._records("iso.calendar.task")}
            return {name: found.filtered(STILL_WAITING[name]) for name, found in records.items()}

        @rule(later=DAYS_LATER,
              moves=st.lists(st.tuples(st.sampled_from(REMINDER_MODELS), st.integers(0, 50), NEW_DEADLINE), max_size=2))
        def run_reminders(self, later, moves):
            """The daily job, some days after its last run, maybe after somebody gave more (or less) time to
            something: a new deadline starts over. Whoever the job reminds must be the responsible of something
            that is still waiting for them, on the milestone of that day, and never twice."""
            self.reminder_day += later
            for model, which, days in moves:
                waiting = self._waiting()[model]
                if waiting:
                    record = waiting[which % len(waiting)]
                    record[record._reminder_deadline] = today + timedelta(days=self.reminder_day + days)
                    stats["move deadline: done"] += 1
            env.flush_all()
            day = today + timedelta(days=self.reminder_day)
            Reminder = env["iso.reminder"].sudo()
            for name in Reminder._reminder_models():
                Model = env[name]
                deadline, user = Model._reminder_deadline, Model._reminder_user
                waiting = Model.sudo().search([]).filtered(STILL_WAITING[name])
                before = Reminder.search([("res_model", "=", name)])
                sent = {(r.res_id, r.deadline, r.milestone) for r in before}

                def due(rec):
                    """Milestone `rec` has to be reminded of on `day`, or None."""
                    done = {m for i, d, m in sent if i == rec.id and d == rec[deadline]}  # noqa: B023
                    found = rec[deadline] and reminder_milestone(rec[deadline], day, bool(done))  # noqa: B023
                    return found[0] if found and found[0] not in done else None

                reminded = Model._send_reminders(today=day)
                env.flush_all()
                assert reminded <= waiting, f"{name}: reminded about something nobody is waiting for"
                new = Reminder.search([("res_model", "=", name)]) - before
                assert len(new) == len(reminded), f"{name}: {len(reminded)} reminded, {len(new)} remembered"
                for r in new:
                    rec = Model.sudo().browse(r.res_id)
                    assert r.milestone == due(rec), f"{name}: reminded of {r.milestone}, {due(rec)} was due"
                    assert r.deadline == rec[deadline], f"{name}: the reminder is of another deadline"
                    assert r.user_id == rec[user], f"{name}: the reminder went to somebody who is not the responsible"
                for rec in waiting - reminded:
                    assert not due(rec) or not rec._iso_reachable(rec[user]), f"{name}: {due(rec)} was due and not sent"
                assert not Model._send_reminders(today=day), f"{name}: the same day reminded twice"
                stats["reminders: sent"] += len(reminded)
                for milestone in new.mapped("milestone"):
                    stats[f"reminders: {milestone.split('_week_')[0].replace('overdue_initial', 'overdue')}"] += 1

        # ------------------------------------------------------------ invariants
        def _check_transitions(self, records, allowed, label):
            for record in records:
                key = (record._name, record.id)
                previous = self.last_state.get(key)
                if previous and previous != record.state:
                    stats[f"{label}: {previous} -> {record.state}"] += 1
                    assert (previous, record.state) in allowed, f"{label} went {previous} -> {record.state}"
                self.last_state[key] = record.state

        def _todos(self, record, user=None):
            activities = record.activity_ids.filtered(lambda a: a.activity_type_id == todo)
            return activities.filtered(lambda a: a.user_id == user) if user else activities

        @invariant()
        def findings_are_consistent(self):
            findings = self._records("iso.finding")
            self._check_transitions(findings, FINDING_TRANSITIONS, "finding")
            for f in findings:
                current = f._current_actions()
                history = f.action_ids - current
                pending = current.filtered(lambda a: a.state == "pending")
                finished = current.filtered(lambda a: a.state == "finished")
                assert all(a.state != "pending" for a in history), f"{f.name}: an action of an earlier round is pending"
                assert all(a.cycle <= f.cycle for a in f.action_ids), f"{f.name}: an action from a future round"
                for action in f.action_ids:
                    expected = 1 if action.state == "pending" else 0
                    assert len(self._todos(action)) == expected, f"{f.name}: to-dos of a {action.state} action"
                    if expected:
                        assert self._todos(action).user_id == action.user_id, f"{f.name}: the to-do is not of the responsible"
                if f.state in CLOSED_FINDING:
                    assert not pending, f"{f.name} is {f.state} with pending actions"
                    assert not self._todos(f), f"{f.name} is {f.state} with open to-dos"
                    assert not f.pending_user_ids, f"{f.name} is {f.state} and still waits for somebody"
                else:
                    assert f.pending_user_ids, f"{f.name} is {f.state} and waits for nobody"
                if f.state == "completed":
                    assert finished, f"{f.name} is completed without a finished action"
                    assert all(a.verification_state != "unverified" for a in finished), f"{f.name}: completed, not verified"
                    all_effective = all(a.verification_state == "ok" for a in finished)
                    assert f.is_verified == all_effective, f"{f.name}: is_verified does not match its actions"
                    assert all_effective or f.child_finding_ids, f"{f.name}: completed with a not effective action"
                if f.state == "pending_analysis":
                    assert f.category == "corrective", f"{f.name}: an improvement waits for an analysis"
                    assert not current, f"{f.name}: actions of the round before its analysis"
                    assert self._todos(f, f.analysis_user_id), f"{f.name}: the analyst has no to-do"
                if f.state == "pending_verification":
                    assert not pending and finished, f"{f.name}: nothing to verify"
                    assert any(a.verification_state == "unverified" for a in finished), f"{f.name}: all verified"
                    assert self._todos(f, f.owner_id), f"{f.name}: the owner has no to-do to verify"
                if f.state == "pending_decision":
                    results = set(finished.mapped("verification_state"))
                    assert results == {"ok", "nok"}, f"{f.name}: pending decision without a mixed result"
                    assert self._todos(f, f.owner_id), f"{f.name}: the owner has no to-do to decide"
                if f.parent_finding_id:
                    assert f.parent_finding_id.state == "completed", f"{f.name}: continues a finding that is not completed"

        @invariant()
        def releases_are_consistent(self):
            releases = self._records("iso.special.release")
            self._check_transitions(releases, RELEASE_TRANSITIONS, "release")
            for r in releases:
                active = r.approval_ids.filtered(lambda a: not a.excluded)
                if r.state == "approved":
                    assert all(a.state == "approved" for a in active), f"{r.name}: approved without every signature"
                    assert r.posventa_confirmed, f"{r.name}: approved without Posventa"
                if r.state == "rejected":
                    assert any(a.state == "rejected" for a in active), f"{r.name}: rejected without a rejection"
                    linked = r.linked_finding_ids.action_ids
                    assert not linked.filtered(lambda a: a.state == "pending"), f"{r.name}: rejected with pending actions"
                if r.state == "draft":
                    assert all(a.state == "pending" for a in r.approval_ids), f"{r.name}: signed while in draft"
                if r.state == "pending_approval":
                    assert not any(a.state == "rejected" for a in active), f"{r.name}: a rejection did not reject it"

        @invariant()
        def requests_are_consistent(self):
            requests = self._records("iso.change.request")
            self._check_transitions(requests, REQUEST_TRANSITIONS, "request")
            for r in requests:
                reviews = r.review_ids.filtered("applies")
                if r.state == "draft":
                    assert not r.final_state, f"{r.name}: a final decision in draft"
                if r.state == "pending_review":
                    assert any(v.state == "pending" for v in reviews), f"{r.name}: in review with nothing to review"
                    assert not any(v.state == "rejected" for v in reviews), f"{r.name}: a rejection did not reject it"
                    for v in reviews.filtered(lambda v: v.state == "pending"):
                        assert self._todos(r, v.user_id), f"{r.name}: the reviewer of {v.area_id.name} has no to-do"
                if r.state in ("pending_approval", "approved"):
                    assert all(v.state == "approved" for v in r.review_ids), f"{r.name}: {r.state} without every review"
                if r.state == "approved":
                    assert r.final_state == "approved" and r.communication_sent, f"{r.name}: approved, not communicated"
                if r.state == "rejected":
                    assert r.final_state == "rejected" or any(v.state == "rejected" for v in reviews), (
                        f"{r.name}: rejected by nobody"
                    )
                for v in r.review_ids.filtered(lambda v: v.state == "approved" and v.applies):
                    assert all(line.applies for line in v.line_ids), f"{r.name}: approved with unanswered questions"

        @invariant()
        def tasks_are_consistent(self):
            tasks = self._records("iso.calendar.task")
            self._check_transitions(tasks, TASK_TRANSITIONS, "task")
            for t in tasks:
                if t.state == "done":
                    assert t.date_completed and (t.comments or "").strip(), f"{t.name}: done without date or comment"
                    assert not self._todos(t), f"{t.name}: done with an open to-do"
                else:
                    assert len(self._todos(t, t.user_id)) == 1, f"{t.name}: not done without exactly one to-do"

        @invariant()
        def reminders_are_consistent(self):
            findings = self._records("iso.finding")
            records = {"iso.finding": findings, "iso.finding.action": findings.action_ids,
                       "iso.calendar.task": self._records("iso.calendar.task")}
            for name in REMINDER_MODELS:
                waiting = records[name].filtered(STILL_WAITING[name])
                sent = env["iso.reminder"].sudo().search([("res_model", "=", name), ("res_id", "in", records[name].ids)])
                keys = [(r.res_id, r.deadline, r.milestone) for r in sent]
                assert len(keys) == len(set(keys)), f"{name}: the same reminder was sent twice"
                for rec in records[name]:
                    count = len(sent.filtered(lambda r: r.res_id == rec.id))  # noqa: B023
                    was_waiting, previous = self.reminded.get((name, rec.id), (True, 0))
                    if not was_waiting and rec not in waiting:
                        assert count == previous, f"{name}: reminded while nobody was waiting for it"
                    self.reminded[name, rec.id] = (rec in waiting, count)

    return IsoSgc


@tagged("post_install", "-at_install", "iso_sgc")
@unittest.skipUnless(st or os.environ.get("ISO_REQUIRE_HYPOTHESIS"), "Hypothesis is not installed (pip install hypothesis)")
class TestProperties(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        def mkuser(login, group="iso_sgc.group_iso_user"):
            return cls.env["res.users"].with_context(no_reset_password=True).create(
                {"name": login, "login": login, "email": f"{login}@example.com",
                 "group_ids": [(6, 0, cls.env.ref(group).ids)]},
            )

        cls.owner, cls.analyst, cls.resp, cls.other = (mkuser(f"prop_{n}") for n in ("owner", "analyst", "resp", "other"))
        cls.admin = mkuser("prop_admin", "iso_sgc.group_iso_admin")
        cls.calendar = cls.env["iso.calendar"].create({"name": "Plan", "year": fields.Date.today().year + 1})

    def test_invariants_hold_in_random_sequences(self):
        self.assertIsNotNone(st, "ISO_REQUIRE_HYPOTHESIS is set and Hypothesis is not installed")
        stats = Counter()
        run_state_machine_as_test(
            _state_machine(self, stats),
            settings=settings(
                max_examples=int(os.environ.get("ISO_HYPOTHESIS_EXAMPLES", "90")),
                stateful_step_count=40,
                derandomize=not os.environ.get("ISO_HYPOTHESIS_RANDOM"),
                deadline=None,
                database=None,
                suppress_health_check=list(HealthCheck),
            ),
        )
        if path := os.environ.get("ISO_HYPOTHESIS_STATS"):  # what the exploration did, to review its reach
            with open(path, "w", encoding="utf-8") as report:
                report.writelines(f"{n:6} {key}\n" for key, n in sorted(stats.items()))
        _logger.info("Operations and transitions explored:\n%s",
                     "\n".join(f"  {n:6} {key}" for key, n in sorted(stats.items())))
        # The exploration must not be empty: if everything were refused, the invariants would hold without
        # testing anything. The main path of each process is required; the rare ones depend on the seed and
        # are only reported.
        main = {
            "finding: pending_analysis -> pending_action", "finding: pending_action -> pending_verification",
            "finding: pending_verification -> completed", "release: draft -> pending_approval",
            "release: pending_approval -> approved", "request: draft -> pending_review",
            "request: pending_review -> pending_approval", "request: pending_approval -> approved",
            "task: not_started -> done",
            "save analysis: refused", "add action: refused",
            "reminders: pre_30", "reminders: pre_3", "reminders: day_of", "reminders: overdue",
        }
        self.assertFalse(main - set(stats), "The exploration did not walk the main paths (raise ISO_HYPOTHESIS_EXAMPLES). Seen: "
                         + "; ".join(f"{key} = {n}" for key, n in sorted(stats.items())))
        every = {f"{label}: {a} -> {b}" for label, transitions in (
            ("finding", FINDING_TRANSITIONS), ("release", RELEASE_TRANSITIONS), ("request", REQUEST_TRANSITIONS),
            ("task", TASK_TRANSITIONS)) for a, b in transitions}
        missing = sorted(every - set(stats))
        _logger.info("Transitions reached: %s of %s. Not reached: %s", len(every) - len(missing), len(every),
                     ", ".join(missing) or "none")


if st:
    VERIFIED = st.sampled_from([None, True, False])
    # A finding of the legacy app with its actions, in any combination of states: also the ones the app should
    # never have left (a completed finding with a pending action) and a state the importer does not know.
    LEGACY_FINDINGS = st.lists(
        st.fixed_dictionaries({
            "status": st.sampled_from([
                "pending_analysis", "pending_action", "pending_verification", "completed", "cancelled", "rejected",
                "archived",
            ]),
            "improvement": st.booleans(),
            "verified": VERIFIED,
            "has_analyst": st.booleans(),
            "actions": st.lists(
                st.fixed_dictionaries({
                    "status": st.sampled_from(["pending", "finished", "cancelled", "rejected", "unknown"]),
                    "verified": VERIFIED,
                }),
                max_size=3,
            ),
        }),
        min_size=1, max_size=5,
    )


@tagged("post_install", "-at_install", "iso_sgc")
@unittest.skipUnless(st or os.environ.get("ISO_REQUIRE_HYPOTHESIS"), "Hypothesis is not installed (pip install hypothesis)")
class TestImportProperties(TransactionCase):
    """The importer of the legacy app, with made-up exports in every combination of states: whatever the export
    says, nothing is lost without a notice, nobody is mailed, closed things are pending on nobody and running it
    again changes nothing."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = test_migracion.load_script()
        group = cls.env.ref("iso_sgc.group_iso_user")
        for login in ("owner", "analyst", "resp"):
            cls.env["res.users"].with_context(no_reset_password=True).create(
                {"name": login, "login": f"{login}@example.com", "email": f"{login}@example.com",
                 "group_ids": [(6, 0, group.ids)]},
            )
        cls.env.company.name = "TMC"
        cls.todo = cls.env.ref("mail.mail_activity_data_todo")

    def _export(self, findings):
        """Write the export of `findings` (as drawn by Hypothesis) to a folder. Returns (folder, finding docs,
        action docs)."""
        make = test_migracion.TestMigracion
        docs, actions = [], []
        for number, drawn in enumerate(findings, start=1):
            extra = {"isVerified": drawn["verified"]} if drawn["verified"] is not None else {}
            if drawn["improvement"]:
                extra.update(findingCategory="improvement", type="Mejora", process="Mejora", analysisResponsibleId=None)
            elif not drawn["has_analyst"]:
                extra.update(analysisResponsibleId=None)
            docs.append(make._finding(f"f{number}", number, drawn["status"], **extra))
            for index, action in enumerate(drawn["actions"]):
                extra = {"isVerified": action["verified"]} if action["verified"] is not None else {}
                actions.append(make._action(f"a{number}_{index}", f"f{number}", action["status"], **extra))
        data = {
            "users": [{"_id": f"u_{n}", "email": f"{n}@example.com", "displayName": n, "role": "user"}
                      for n in ("owner", "analyst", "resp")],
            "findings": docs, "correctiveActions": actions,
        }
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: [p.unlink() for p in folder.iterdir()] and folder.rmdir())
        for name, content in data.items():
            (folder / f"{name}.json").write_text(json.dumps(content), encoding="utf-8")
        return folder, docs, actions

    def _todos(self, records):
        return records.activity_ids.filtered(lambda a: a.activity_type_id == self.todo)

    def _check(self, findings):
        env = self.env
        folder, docs, actions = self._export(findings)
        mails = env["mail.mail"].sudo().search_count([])
        imp = self.script.Importer(env, folder, {"empresa_por_defecto": "TMC"}).run()

        # Every document was loaded or left out with a notice.
        for collection, exported in (("findings", docs), ("correctiveActions", actions)):
            count = imp.counts[collection]
            assert count["creados"] + count["omitidos"] == len(exported), f"{collection}: {dict(count)} of {len(exported)}"
        assert sum(len(refs) for refs in imp.issues.values()) >= sum(c["omitidos"] for c in imp.counts.values()), (
            "something was left out without a notice")
        assert env["mail.mail"].sudo().search_count([]) == mails, "the import queued a mail"

        loaded = 0
        for doc in docs:
            finding = imp.records.get(("findings", doc["_id"]))
            if not finding:
                assert doc["status"] == "archived", f"{doc['status']} finding was left out"
                continue
            loaded += 1
            finding = finding.sudo()
            pending = finding.action_ids.filtered(lambda a: a.state == "pending")
            assert finding.state == doc["status"], f"{finding.name}: {doc['status']} arrived as {finding.state}"
            assert not self._todos(finding.action_ids - pending), f"{finding.name}: a to-do on an action that is not pending"
            if finding.state != "pending_action":
                assert not self._todos(finding.action_ids), f"{finding.name}: {finding.state} with a to-do on an action"
            if finding.state in CLOSED_FINDING:
                assert not self._todos(finding), f"{finding.name}: {finding.state} with an open to-do"
                assert not finding.pending_user_ids, f"{finding.name}: {finding.state} and still waits for somebody"
            if finding.state == "pending_analysis" and finding.analysis_user_id:
                assert self._todos(finding).user_id == finding.analysis_user_id, f"{finding.name}: the analyst has no to-do"
            if finding.state == "pending_verification":
                assert self._todos(finding).user_id == finding.owner_id, f"{finding.name}: the owner has no to-do to verify"
            for action in pending if finding.state == "pending_action" else ():
                assert self._todos(action).user_id == action.user_id, f"{finding.name}: a pending action without its to-do"
        assert loaded == imp.counts["findings"]["creados"]
        # Of the actions, only the ones in an unknown state or of a finding that was left out stay behind.
        expected = sum(
            action["status"] != "unknown"
            for drawn in findings if drawn["status"] != "archived" for action in drawn["actions"])
        assert imp.counts["correctiveActions"]["creados"] == expected, (
            f"{expected} actions had to be loaded, {dict(imp.counts['correctiveActions'])}: {dict(imp.issues)}")

        # Running it again changes nothing.
        models = ("iso.finding", "iso.finding.action", "mail.activity", "mail.message")
        before = {m: env[m].sudo().search_count([]) for m in models}
        again = self.script.Importer(env, folder, {"empresa_por_defecto": "TMC"}).run()
        assert not sum(c["creados"] for c in again.counts.values()), "the second run created something"
        assert before == {m: env[m].sudo().search_count([]) for m in models}, "the second run changed something"

        # A finding recorded afterwards gets a number nobody has.
        owner = env["res.users"].search([("login", "=", "owner@example.com")])
        analyst = env["res.users"].search([("login", "=", "analyst@example.com")])
        new = env["iso.finding"].with_user(owner).create(
            {**finding_options(env), "description": "d", "owner_id": owner.id, "analysis_user_id": analyst.id})
        same = env["iso.finding"].sudo().search_count([("name", "=", new.name), ("company_id", "=", new.company_id.id)])
        assert same == 1, f"{new.name} is the number of an imported finding"

    def test_any_export_lands_consistent(self):
        self.assertIsNotNone(st, "ISO_REQUIRE_HYPOTHESIS is set and Hypothesis is not installed")
        seen = Counter()

        @settings(
            max_examples=int(os.environ.get("ISO_HYPOTHESIS_EXAMPLES", "60")),
            derandomize=not os.environ.get("ISO_HYPOTHESIS_RANDOM"),
            deadline=None, database=None, suppress_health_check=list(HealthCheck),
        )
        @given(findings=LEGACY_FINDINGS)
        def check(findings):
            savepoint = self.env.cr.savepoint()  # every export is undone when it ends
            try:
                self._check(findings)
                seen.update(f["status"] for f in findings)
                seen["exports"] += 1
                seen["actions"] += sum(len(f["actions"]) for f in findings)
            finally:
                savepoint.close(rollback=True)
                self.env.invalidate_all()

        check()
        _logger.info("Exports imported: %s", ", ".join(f"{key} = {n}" for key, n in sorted(seen.items())))
        # The exploration must not be empty: every state of the legacy app has to have been imported.
        missing = {"pending_analysis", "pending_action", "pending_verification", "completed", "cancelled", "rejected"} - set(seen)
        self.assertFalse(missing, f"No export had a finding in: {sorted(missing)} (raise ISO_HYPOTHESIS_EXAMPLES)")

