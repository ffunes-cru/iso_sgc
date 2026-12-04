import importlib.util
import json
import tempfile
from datetime import date, datetime
from pathlib import Path

from odoo.tests import TransactionCase, tagged

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "migracion" / "importar_odoo.py"


def load_script():
    """The importer is a script for `odoo shell`, not a module: load it from its file."""
    spec = importlib.util.spec_from_file_location("iso_importar_odoo", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def at(day, hour="03:00:00"):
    """A timestamp as the legacy app stored it (local midnight is 03:00 UTC)."""
    return f"2026-{day}T{hour}+00:00"


@tagged("post_install", "-at_install", "iso_sgc")
class TestMigracion(TransactionCase):
    """Importing the legacy app's export with its states. Every person and text here is made up."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.script = load_script()
        group = cls.env.ref("iso_sgc.group_iso_user")
        for login in ("owner", "analyst", "resp", "signer", "posventa"):
            cls.env["res.users"].with_context(no_reset_password=True).create(
                {"name": login, "login": f"{login}@example.com", "email": f"{login}@example.com",
                 "group_ids": [(6, 0, group.ids)]},
            )
        cls.company = cls.env.company
        cls.company.name = "TMC"

    # ------------------------------------------------------------ made-up export
    def _export(self, **override):
        signature = {"userId": "u_signer", "userEmail": "signer@example.com", "userName": "S", "status": "approved",
                     "comments": "ok", "actionDate": "2026-02-03T12:00:00.000Z", "excluded": False}
        review = {"applies": True, "responsibleId": "u_signer", "status": "approved", "comments": "",
                  "actionDate": "2026-02-05T12:00:00.000Z", "deadline": at("02-10"),
                  "checklist": [
                      {"id": "q1", "question": "¿Cambia el layout?", "applies": "SI", "requiresAction": "SI", "findingId": "f_change"},
                      {"id": "q2", "question": "¿Cambia un plano?", "applies": "NA", "requiresAction": ""},
                  ]}
        data = {
            "users": [
                {"_id": f"u_{n}", "email": f"{n}@example.com", "displayName": n, "role": "user"}
                for n in ("owner", "analyst", "resp", "signer", "posventa")
            ],
            "special_releases": [
                {"_id": "r1", "releaseNumber": 7, "type": "finished_product", "company": "TMC", "date": at("02-01"),
                 "deviationDescription": "Pintura", "clientImpact": "Ninguno", "creatorId": "u_owner", "status": "approved",
                 "createdAt": at("02-01", "10:00:00.000000"), "ofNumber": "OF-1",
                 "approvals": {"calidad": signature, "comercial": signature, "operaciones": signature,
                               "ingenieria": {"userId": "", "userEmail": "", "userName": "", "status": "pending", "excluded": True}},
                 "notifications": {"posventa": {"userId": "u_posventa", "confirmed": True, "confirmedDate": "2026-02-04T12:00:00.000Z"}},
                 "linkedActions": [{"id": "x", "findingId": "f_release", "findingNumber": 3}]},
                {"_id": "r2", "releaseNumber": 8, "type": "raw_material", "company": "TMC", "date": at("03-01"),
                 "deviationDescription": "Chapa", "clientImpact": "Bajo", "creatorId": "u_owner", "status": "pending_approval",
                 "createdAt": at("03-01", "10:00:00.000000"), "vendor": "Proveedor inventado",
                 "approvals": {a: {**signature, "status": "pending", "actionDate": ""} for a in ("calidad", "ingenieria", "comercial", "operaciones")},
                 "notifications": {"posventa": {"userId": "u_posventa", "confirmed": False}}},
            ],
            "change_requests": [
                {"_id": "c1", "changeNumber": 4, "title": "Mover la línea", "company": "TMC", "description": "d",
                 "objective": "o", "mission": "Productividad", "currentSituation": "a", "proposedSituation": "b",
                 "impactAnalysis": "i", "creatorId": "u_owner", "status": "approved", "createdAt": at("02-01", "09:00:00.000000"),
                 "reviews": {"produccion": review, "calidad": {"applies": False, "status": "approved", "checklist": []}},
                 "finalApproverId": "u_signer", "finalApprovalStatus": "approved", "finalApprovalComments": "Adelante",
                 "finalApprovalDate": "2026-02-08T12:00:00.000Z", "communicationSent": True,
                 "communicationSentDate": "2026-02-09T12:00:00.000Z", "communicationNotes": "A todos"},
            ],
            "findings": [
                self._finding("f_done", 1, "completed", isVerified=True, verificationDate=at("03-10", "15:00:00.000000")),
                self._finding("f_open", 2, "pending_action"),
                self._finding("f_release", 3, "pending_action", isSpecialRelease=True, origin="Muro/ Control de Calidad"),
                self._finding("f_change", 4, "pending_action", changeRequestId="c1", origin="Gestión de Cambios"),
                self._finding("f_new", 5, "pending_analysis"),
                self._finding("f_verify", 6, "pending_verification"),
                self._finding("f_idea", 1, "pending_action", findingCategory="improvement", type="Mejora", process="Mejora",
                              analysisResponsibleId=None),
            ],
            "analysis": [
                {"_id": "current", "_path": "findings/f_done/analysis/current", "summary": "Faltó capacitación",
                 "contingencyActions": "Se separó el lote", "createdAt": at("01-20", "10:00:00.000000")},
            ],
            "correctiveActions": [
                self._action("a1", "f_done", "finished", isVerified=True, executionDate=at("03-01", "14:00:00.000000"),
                             implementationComment="Hecho", verificationDate=at("03-10", "15:00:00.000000")),
                self._action("a2", "f_done", "cancelled", implementationComment="No hizo falta"),
                self._action("a3", "f_open", "pending"),
                self._action("a4", "f_verify", "finished", implementationComment="Hecho"),
                self._action("a5", "f_idea", "pending"),
            ],
            "iso_calendars": [
                {"_id": "cal", "id": "cal", "year": 2026, "name": "Plan 2026", "description": "", "createdAt": at("01-02", "10:00:00.000000")},
            ],
            "tasks": [
                {"_id": "t1", "_path": "iso_calendars/cal/tasks/t1", "calendarId": "cal", "name": "Auditoría Interna: Producción - T1",
                 "originalTaskName": "Auditoría Interna", "frequency": "Trimestral", "instanceLabel": "T1",
                 "responsibleId": "u_resp", "deadline": at("03-31"), "status": "Finalizado", "comments": "Conforme",
                 "auditedPersonnel": "Dos personas", "completedAt": at("03-20"), "auditReportLink": "https://example.com/informe",
                 "strengths": "Orden", "sharedEmails": ["owner@example.com"], "year": 2026, "createdAt": at("01-02", "11:00:00.000000"),
                 "opportunities": [{"id": "o1", "text": "Mejorar la señalización", "isConfirmed": True, "responsibleId": "u_resp",
                                    "deadline": "2026-05-01", "linkedFindingId": "f_idea", "linkedFindingNumber": 1}],
                 "minorNonConformities": [{"id": "m1", "text": "", "process": "", "isConfirmed": False, "responsibleId": "", "deadline": ""}],
                 "majorNonConformities": []},
                {"_id": "t2", "_path": "iso_calendars/cal/tasks/t2", "calendarId": "cal", "name": "Evaluación de proveedores - Instancia Anual",
                 "originalTaskName": "Evaluación de proveedores", "frequency": "Anual", "instanceLabel": "Instancia Anual",
                 "responsibleId": "u_resp", "deadline": at("11-30"), "status": "No iniciado", "comments": "", "year": 2026,
                 "createdAt": at("01-02", "11:30:00.000000")},
            ],
        }
        data.update(override)
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: [p.unlink() for p in folder.iterdir()] and folder.rmdir())
        for name, docs in data.items():
            (folder / f"{name}.json").write_text(json.dumps(docs), encoding="utf-8")
        return folder

    @staticmethod
    def _finding(doc_id, number, status, **extra):
        doc = {
            "_id": doc_id, "findingNumber": number, "company": "TMC", "findingDate": at("01-15"),
            "origin": "Auditoría Interna", "type": "No conformidad menor", "process": "Calidad",
            "description": f"Hallazgo {doc_id}", "ownerId": "u_owner", "ownerEmail": "owner@example.com",
            "analysisResponsibleId": "u_analyst", "analysisDeadline": at("12-20"), "status": status,
            "findingCategory": "corrective", "createdAt": at("01-15", f"10:{number:02d}:00.000000"),
        }
        doc.update(extra)
        return doc

    @staticmethod
    def _action(doc_id, finding, status, **extra):
        return {
            "_id": doc_id, "_path": f"findings/{finding}/correctiveActions/{doc_id}", "description": f"Acción {doc_id}",
            "responsibleId": "u_resp", "responsibleEmail": "resp@example.com", "deadline": at("02-28"), "status": status,
            "createdAt": at("01-21", "10:00:00.000000"), **extra,
        }

    def _run(self, folder=None, **config):
        config.setdefault("empresa_por_defecto", "TMC")  # the made-up planning has no company, as most real ones
        return self.script.Importer(self.env, folder or self._export(), config).run()

    def _finding_named(self, name):
        return self.env["iso.finding"].search([("name", "=", name)])

    def _todos(self, record):
        return sorted(record.activity_ids.mapped("user_id.login"))

    # ------------------------------------------------------------ everything arrives
    def test_counts_and_nothing_left_out(self):
        imp = self._run()
        self.assertEqual(
            {k: v["creados"] for k, v in imp.counts.items()},
            {"special_releases": 2, "change_requests": 1, "findings": 7, "correctiveActions": 5, "iso_calendars": 1, "tasks": 2},
        )
        self.assertFalse(imp.issues, imp.issues)
        self.assertTrue(imp.can_apply)
        self.assertFalse(imp.missing_people)

    def test_no_mail_is_queued(self):
        before = self.env["mail.mail"].sudo().search_count([])
        self._run()
        self.assertEqual(self.env["mail.mail"].sudo().search_count([]), before)

    # ------------------------------------------------------------ findings
    def test_closed_finding_keeps_its_story(self):
        self._run()
        f = self._finding_named("H-0001")
        self.assertEqual((f.state, f.is_verified), ("completed", True))
        self.assertEqual(f.verification_date, datetime(2026, 3, 10, 15, 0))
        self.assertEqual(f.finding_date, date(2026, 1, 15), "local midnight stored as 03:00 UTC is still the 15th")
        self.assertEqual((f.analysis_summary, f.contingency_actions), ("Faltó capacitación", "Se separó el lote"))
        self.assertEqual(f.create_date, datetime(2026, 1, 15, 10, 1))
        done, cancelled = f.action_ids.sorted("name")
        self.assertEqual((done.state, done.verification_state, done.implementation_comment), ("finished", "ok", "Hecho"))
        self.assertEqual(done.execution_date, datetime(2026, 3, 1, 14, 0))
        self.assertEqual((cancelled.state, cancelled.verification_state), ("cancelled", "unverified"))
        self.assertFalse(f.activity_ids | f.action_ids.activity_ids, "nothing is pending on a closed finding")

    def test_open_things_land_in_the_agenda(self):
        self._run()
        open_ = self._finding_named("H-0002")
        self.assertEqual(open_.state, "pending_action")
        self.assertEqual(self._todos(open_.action_ids), ["resp@example.com"])
        self.assertEqual(open_.action_ids.date_deadline, date(2026, 2, 28), "a past deadline is kept")
        self.assertEqual(self._todos(self._finding_named("H-0005")), ["analyst@example.com"])
        verify = self._finding_named("H-0006")
        self.assertEqual(verify.state, "pending_verification")
        self.assertEqual(self._todos(verify), ["owner@example.com"])
        self.assertFalse(verify.action_ids.activity_ids)

    def test_improvement_has_its_own_series(self):
        self._run()
        idea = self._finding_named("M-0001")
        self.assertEqual((idea.category, idea.state), ("improvement", "pending_action"))
        self.assertFalse(idea.analysis_user_id)

    def test_numbering_continues_after_the_import(self):
        # Other tests already used numbers (a database sequence does not roll back): start from a known point.
        self.env["ir.sequence"].search([("code", "=like", "iso.%")]).write({"number_next_actual": 1})
        self._run()
        self.assertEqual(self.env["ir.sequence"].next_by_code("iso.finding"), "H-0007")
        self.assertEqual(self.env["ir.sequence"].next_by_code("iso.finding.improvement"), "M-0002")
        self.assertEqual(self.env["ir.sequence"].next_by_code("iso.special.release"), "LE-0009")
        self.assertEqual(self.env["ir.sequence"].next_by_code("iso.change.request"), "SC-0005")

    def test_numbering_never_goes_back(self):
        self.env["ir.sequence"].search([("code", "=", "iso.finding")]).number_next_actual = 500
        self._run()
        self.assertEqual(self.env["ir.sequence"].next_by_code("iso.finding"), "H-0500")

    # ------------------------------------------------------------ special releases
    def test_signed_release(self):
        self._run()
        r = self.env["iso.special.release"].search([("name", "=", "LE-0007")])
        self.assertEqual((r.state, r.posventa_confirmed, r.of_number), ("approved", True, "OF-1"))
        rows = {a.area: a for a in r.approval_ids}
        self.assertEqual((rows["calidad"].state, rows["calidad"].user_id.login), ("approved", "signer@example.com"))
        self.assertEqual(rows["calidad"].action_date, datetime(2026, 2, 3, 12, 0))
        self.assertTrue(rows["ingenieria"].excluded)
        self.assertEqual(r.linked_finding_ids.name, "H-0003", "the release says which finding is its own")
        self.assertFalse(r.activity_ids)

    def test_release_waiting_for_signatures(self):
        self._run()
        r = self.env["iso.special.release"].search([("name", "=", "LE-0008")])
        self.assertEqual((r.state, r.release_type, r.vendor), ("pending_approval", "raw_material", "Proveedor inventado"))
        self.assertEqual(self._todos(r), ["posventa@example.com", "signer@example.com"])

    # ------------------------------------------------------------ change requests
    def test_approved_change_request(self):
        self._run()
        c = self.env["iso.change.request"].search([("name", "=", "SC-0004")])
        self.assertEqual((c.state, c.mission, c.final_state, c.communication_sent), ("approved", "productivity", "approved", True))
        self.assertEqual(c.final_approver_id.login, "signer@example.com")
        review = c.review_ids.filtered(lambda v: v.area_id.code == "produccion")
        self.assertEqual((review.applies, review.state, review.date_deadline), (True, "approved", date(2026, 2, 10)))
        self.assertEqual(
            [(ln.name, ln.applies, ln.requires_action, ln.finding_id.name) for ln in review.line_ids],
            [("¿Cambia el layout?", "yes", "yes", "H-0004"), ("¿Cambia un plano?", "no", False, False)],
        )
        self.assertEqual(c.linked_finding_ids.name, "H-0004")
        untouched = c.review_ids.filtered(lambda v: v.area_id.code == "hse")
        self.assertTrue(untouched.line_ids, "an area the export does not mention keeps the template questions")

    # ------------------------------------------------------------ planning
    def test_finished_audit_and_pending_task(self):
        self._run()
        audit = self.env["iso.calendar.task"].search([("name", "=", "Auditoría Interna: Producción - T1")])
        self.assertEqual((audit.state, audit.is_audit, audit.frequency, audit.label), ("done", True, "quarterly", "T1"))
        self.assertEqual((audit.date_completed, audit.date_deadline), (date(2026, 3, 20), date(2026, 3, 31)))
        self.assertEqual(audit.shared_user_ids.login, "owner@example.com")
        self.assertEqual(
            [(ln.kind, ln.text, ln.finding_id.name) for ln in audit.line_ids], [("opportunity", "Mejorar la señalización", "M-0001")],
        )
        self.assertFalse(audit.activity_ids)
        self.assertIn("https://example.com/informe", "".join(audit.message_ids.mapped("body")))
        pending = self.env["iso.calendar.task"].search([("name", "=", "Evaluación de proveedores - Instancia Anual")])
        self.assertEqual((pending.state, pending.is_audit, pending.calendar_id.year), ("not_started", False, 2026))
        self.assertEqual(self._todos(pending), ["resp@example.com"])

    # ------------------------------------------------------------ repeatable
    def test_running_again_creates_nothing(self):
        folder = self._export()
        self._run(folder)
        counts = {m: self.env[m].search_count([]) for m in ("iso.finding", "iso.finding.action", "iso.calendar.task", "mail.activity")}
        again = self._run(folder)
        self.assertEqual(sum(c["creados"] for c in again.counts.values()), 0)
        self.assertEqual(again.counts["findings"]["ya estaban"], 7)
        self.assertEqual(counts, {m: self.env[m].search_count([]) for m in counts})

    def test_what_changed_in_odoo_is_left_alone(self):
        folder = self._export()
        self._run(folder)
        f = self._finding_named("H-0002")
        f.action_ids.with_user(f.action_ids.user_id).action_execute("finished", "listo")
        self._run(folder)
        self.assertEqual((f.state, f.action_ids.state), ("pending_verification", "finished"))

    # ------------------------------------------------------------ people
    def test_missing_person_leaves_the_document_out(self):
        findings = [self._finding("f_x", 9, "pending_analysis", ownerId="u_ghost", ownerEmail="ghost@example.com")]
        imp = self._run(self._export(findings=findings, correctiveActions=[], analysis=[]))
        self.assertEqual(imp.counts["findings"]["omitidos"], 1)
        self.assertEqual(dict(imp.missing_people), {"ghost@example.com": 1})
        self.assertNotIn("ghost", imp.report(), "the shareable report never names people")
        self.assertIn("ghost@example.com", imp.people_report())
        self.assertTrue(imp.can_apply, "it can be applied now and completed once the person exists")

    def test_missing_person_can_be_created(self):
        findings = [self._finding("f_x", 9, "pending_analysis", ownerId="u_ghost", ownerEmail="ghost@example.com")]
        imp = self._run(self._export(findings=findings, correctiveActions=[], analysis=[]), usuarios_faltantes="crear")
        user = self.env["res.users"].search([("login", "=", "ghost@example.com")])
        self.assertTrue(user.has_group("iso_sgc.group_iso_user"))
        self.assertFalse(user.has_group("iso_sgc.group_iso_admin"))
        self.assertEqual((imp.created_users, self._finding_named("H-0009").owner_id), (1, user))

    def test_person_mapped_to_another_login(self):
        findings = [self._finding("f_x", 9, "pending_analysis", ownerId="u_ghost", ownerEmail="ghost@example.com")]
        self._run(self._export(findings=findings, correctiveActions=[], analysis=[]), usuarios={"ghost@example.com": "owner@example.com"})
        self.assertEqual(self._finding_named("H-0009").owner_id.login, "owner@example.com")

    # ------------------------------------------------------------ decisions that block
    def test_unknown_catalog_value_blocks_until_decided(self):
        findings = [self._finding("f_x", 9, "pending_analysis", origin="Auditoria interna 2", process="Pintura")]
        folder = self._export(findings=findings, correctiveActions=[], analysis=[])
        imp = self._run(folder)
        self.assertFalse(imp.can_apply)
        self.assertEqual(dict(imp.blocking["origenes"]), {"Auditoria interna 2": 1}, "similar names are not merged")
        self.assertIn("«Auditoria interna 2»", imp.report())
        decided = self._run(folder, origenes={"Auditoria interna 2": "Auditoría Interna"}, procesos={"Pintura": "Pintura"})
        self.assertTrue(decided.can_apply)
        f = self._finding_named("H-0009")
        self.assertEqual(f.origin_id, self.env.ref("iso_sgc.finding_origin_internal_audit"))
        self.assertEqual(f.process_id.name, "Pintura", "a name asked for in the equivalences is created")

    def test_unknown_company_blocks(self):
        findings = [self._finding("f_x", 9, "pending_analysis", company="Otra")]
        folder = self._export(findings=findings, correctiveActions=[], analysis=[])
        self.assertEqual(dict(self._run(folder).blocking["empresas"]), {"Otra": 1})
        self.assertTrue(self._run(folder, empresas={"Otra": "TMC"}).can_apply)

    def test_documents_without_company_need_a_default(self):
        imp = self._run(empresa_por_defecto="")
        self.assertEqual(dict(imp.blocking["empresa_por_defecto"]), {"documentos sin empresa": 1})
        self.assertEqual((imp.counts["iso_calendars"]["omitidos"], imp.counts["tasks"]["omitidos"]), (1, 2))
        self.assertFalse(imp.can_apply)

    def test_long_description_is_cut_and_kept_in_a_note(self):
        findings = [self._finding("f_x", 9, "pending_analysis", description="x" * 2500)]
        imp = self._run(self._export(findings=findings, correctiveActions=[], analysis=[]))
        f = self._finding_named("H-0009")
        self.assertEqual(len(f.description), 2000)
        self.assertIn("x" * 2500, "".join(f.message_ids.mapped("body")))
        self.assertEqual(imp.issues["descripción de más de 2000 caracteres: quedó cortada, y completa en una nota"], ["H-0009"])
