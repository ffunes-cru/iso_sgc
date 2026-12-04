import base64
import io
from datetime import timedelta

import openpyxl

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.iso_sgc.tools import finding_import
from odoo.addons.iso_sgc.tools.finding_import import COLUMNS


@tagged("post_install", "-at_install", "iso_sgc")
class TestFindingImport(TransactionCase):
    """Importing findings and actions from a spreadsheet. All the people and texts here are made up."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

        def mkuser(login, group):
            return cls.env["res.users"].with_context(no_reset_password=True).create(
                {"name": login, "login": login, "email": f"{login}@example.com",
                 "group_ids": [(6, 0, cls.env.ref(group).ids)]},
            )

        cls.admin = mkuser("imp_admin", "iso_sgc.group_iso_admin")
        cls.owner, cls.analyst, cls.resp = (mkuser(f"imp_{n}", "iso_sgc.group_iso_user") for n in ("owner", "analyst", "resp"))
        cls.today = fields.Date.context_today(cls.env["iso.finding"])
        cls.base = {
            "category": "Correctivo", "date": "15/03/2026", "origin": "Auditoría Interna", "type": "no conformidad MENOR",
            "process": "Calidad", "description": "Falta un registro", "owner": "imp_owner@example.com",
            "analyst": "IMP_ANALYST@example.com", "analysis_deadline": "2026-03-30",
        }

    # ------------------------------------------------------------ helpers
    def _xlsx(self, rows):
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.append(list(COLUMNS.values()))
        for row in rows:
            sheet.append([row.get(key, "") for key in COLUMNS])
        buffer = io.BytesIO()
        book.save(buffer)
        return buffer.getvalue()

    def _wizard(self, rows=None, content=None, filename="hallazgos.xlsx", user=None):
        content = content if content is not None else self._xlsx(rows)
        return self.env["iso.finding.import.wizard"].with_user(user or self.admin).create(
            {"file": base64.b64encode(content), "filename": filename},
        )

    def _row(self, ref, **kw):
        return {**self.base, "ref": ref, **kw}

    def _with_action(self, ref, **kw):
        deadline = (self.today + timedelta(days=10)).strftime("%d/%m/%Y")
        return self._row(
            ref, **{"analysis": "Causa raíz", "action": "Capacitar", "action_user": "imp_resp", "action_deadline": deadline, **kw},
        )

    # ------------------------------------------------------------ a valid file
    def test_check_creates_nothing_and_import_follows_the_workflow(self):
        before = self.env["iso.finding"].search_count([])
        wiz = self._wizard([
            self._with_action("P-1"),
            self._with_action("P-1", action="Actualizar el instructivo"),
            self._row("P-2"),
            {"ref": "P-3", "category": "Mejora", "origin": "Autogenerada", "description": "Idea", "owner": "imp_owner",
             "action": "Probar", "action_user": "imp_resp@example.com", "action_deadline": "2020-01-31"},
        ])
        wiz.action_check()
        self.assertEqual(self.env["iso.finding"].search_count([]), before, "the check creates nothing")
        self.assertEqual((wiz.state, wiz.finding_count, wiz.action_count, wiz.error_count), ("checked", 3, 3, 0))
        self.assertEqual(wiz.line_ids.mapped("status"), ["ok"] * 4)

        mails = self.env["mail.mail"].sudo().search_count([])
        wiz.action_import()
        self.assertEqual(self.env["mail.mail"].sudo().search_count([]), mails, "an import sends no mails")
        f1, f2, f3 = wiz.created_finding_ids.sorted("import_ref")
        self.assertRegex(f1.name, r"^H-\d+$")
        self.assertRegex(f3.name, r"^M-\d+$", "improvements keep their own numbering")
        self.assertEqual((f1.state, f1.owner_id, f1.analysis_user_id), ("pending_action", self.owner, self.analyst))
        self.assertEqual((f1.origin_id.name, f1.type_id.name, f1.process_id.name),
                         ("Auditoría Interna", "No conformidad menor", "Calidad"), "lists are matched ignoring case")
        self.assertEqual(str(f1.finding_date), "2026-03-15")
        self.assertEqual(sorted(f1.action_ids.mapped("name")), ["Actualizar el instructivo", "Capacitar"])
        self.assertEqual(f1.action_ids.user_id, self.resp)
        self.assertEqual(len(f1.action_ids.activity_ids), 2, "each responsible gets the to-do")
        self.assertEqual((f2.state, f2.activity_ids.user_id), ("pending_analysis", self.analyst))
        self.assertEqual((f3.state, f3.category), ("pending_action", "improvement"))
        self.assertEqual(str(f3.action_ids.date_deadline), "2020-01-31", "a deadline that already passed is kept")
        self.assertEqual(wiz.action_view_findings()["domain"], [("id", "in", wiz.created_finding_ids.ids)])

    def test_importing_again_does_not_duplicate(self):
        rows = [self._with_action("R-1"), self._row("R-2")]
        first = self._wizard(rows)
        first.action_check()
        first.action_import()
        again = self._wizard([*rows, self._row("R-3")])
        again.action_check()
        self.assertEqual((again.finding_count, again.skipped_count, again.error_count), (1, 2, 0))
        again.action_import()
        self.assertEqual(again.created_finding_ids.import_ref, "R-3")
        self.assertEqual(self.env["iso.finding"].search_count([("import_ref", "in", ["R-1", "R-2", "R-3"])]), 3)

    # ------------------------------------------------------------ rows with errors
    def test_errors_are_reported_by_row_and_the_rest_is_imported(self):
        wiz = self._wizard([
            self._row("E-1", origin="No existe"),                        # row 2
            self._row("E-2", owner="nadie@example.com"),                 # row 3
            self._row("E-3", type=""),                                   # row 4
            self._row("E-4", date="ayer"),                               # row 5
            self._row("E-5", action="Hacer", action_user="imp_resp", action_deadline="01/02/2027"),  # row 6: no analysis
            self._row("", description="sin referencia"),                 # row 7
            self._row("E-7"),                                            # row 8: fine
            self._row("E-7", description="Otro hallazgo"),               # row 9: same reference, other finding
            self._row("E-9"),                                            # row 10: fine
        ])
        wiz.action_check()
        errors = {ln.row: ln.message for ln in wiz.line_ids if ln.status == "error"}
        self.assertEqual(sorted(errors), [2, 3, 4, 5, 6, 7, 8, 9])
        for row, text in ((2, "not in the list"), (3, "no user"), (4, "Tipo is required"), (5, "not a date"),
                          (6, "Análisis de causa"), (7, "Referencia is required"), (9, "same Referencia")):
            self.assertIn(text, errors[row], row)
        self.assertEqual((wiz.finding_count, wiz.error_count), (1, 8))
        wiz.action_import()
        self.assertEqual(wiz.created_finding_ids.mapped("import_ref"), ["E-9"])

    def test_a_bad_file_is_refused_with_a_clear_message(self):
        with self.assertRaises(UserError):
            self._wizard(content=b"this is not a spreadsheet").action_check()
        with self.assertRaises(UserError):  # no Referencia column
            self._wizard(content="Origen;Descripción\nx;y\n".encode(), filename="a.csv").action_check()
        empty = self._wizard([])
        with self.assertRaises(UserError):
            empty.action_check()
        with self.assertRaises(UserError):
            empty.action_import()

    def test_csv_with_semicolons_and_accents(self):
        header = ";".join(COLUMNS[k] for k in ("ref", "origin", "type", "process", "description", "owner", "analyst"))
        content = f"﻿{header}\nC-1;Auditoría Interna;Multa;Compras;Descripción con ñ;imp_owner;imp_analyst\n"
        wiz = self._wizard(content=content.encode(), filename="planilla.CSV")
        wiz.action_check()
        self.assertEqual((wiz.finding_count, wiz.error_count), (1, 0))
        wiz.action_import()
        self.assertEqual(wiz.created_finding_ids.description, "Descripción con ñ")

    # ------------------------------------------------------------ template and permissions
    def test_template_has_the_columns_and_the_lists(self):
        wiz = self._wizard([])
        action = wiz.action_download_template()
        attachment = self.env["ir.attachment"].browse(int(action["url"].split("/")[3].split("?")[0]))
        book = openpyxl.load_workbook(io.BytesIO(base64.b64decode(attachment.datas)))
        self.assertEqual([c.value for c in book["Hallazgos"][1]], list(COLUMNS.values()))
        lists = {column[0].value: [c.value for c in column[1:] if c.value] for column in book["Listas"].iter_cols()}
        self.assertIn("Auditoría Interna", lists["Origen"])
        self.assertIn("Calidad", lists["Proceso"])
        # The example row of the template is itself readable by the importer.
        rows, missing = finding_import.read_rows(base64.b64decode(attachment.datas), "plantilla.xlsx")
        self.assertEqual((len(rows), missing), (1, []))

    def test_only_administrators_import(self):
        with self.assertRaises(AccessError):
            self._wizard([self._row("X-1")], user=self.owner)
