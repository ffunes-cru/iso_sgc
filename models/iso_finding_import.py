import base64
import json

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.iso_sgc.tools import finding_import
from odoo.addons.iso_sgc.tools.finding_import import COLUMNS, normalize


class IsoFindingImportWizard(models.TransientModel):
    """Loads findings and their actions from a spreadsheet (xlsx or csv), for administrators.

    Two steps: *Check* reads the file and shows, row by row, what would be created and what is wrong, without
    creating anything; *Import* then creates the findings that have no error. Findings are created through the
    normal workflow (numbering, analysis, actions), never by writing states. A finding already imported (same
    reference and company) is skipped, so a corrected file can be loaded again.
    """

    _name = "iso.finding.import.wizard"
    _description = "Import findings from a spreadsheet"

    file = fields.Binary("Spreadsheet", help="File .xlsx or .csv with the columns of the template.")
    filename = fields.Char(help="Name of the uploaded file; its extension tells the format.")
    state = fields.Selection(
        [("upload", "Upload"), ("checked", "Checked"), ("done", "Imported")], default="upload", required=True,
        help="Step of the import: upload the file, review the check, imported.",
    )
    line_ids = fields.One2many(
        "iso.finding.import.line", "wizard_id", "Rows", help="Result of the check, one line per row of the sheet.",
    )
    finding_count = fields.Integer("Findings to create", readonly=True, help="Findings without errors, ready to import.")
    action_count = fields.Integer("Actions to create", readonly=True, help="Actions of the findings without errors.")
    skipped_count = fields.Integer("Already imported", readonly=True, help="Findings that were imported before.")
    error_count = fields.Integer("Rows with errors", readonly=True, help="Rows that cannot be imported as they are.")
    payload = fields.Text(help="Checked findings, kept between the check and the import.")
    created_finding_ids = fields.Many2many("iso.finding", string="Created findings", help="Findings created by this import.")

    @api.model
    def _check_admin(self):
        if not self.env.user.has_group("iso_sgc.group_iso_admin"):
            raise AccessError(self.env._("Only administrators can import findings."))

    # ---------------------------------------------------------------- template
    def action_download_template(self):
        """Download the template: columns, an example and the valid values of each list."""
        self._check_admin()
        lists = {
            "Empresa": self.env.companies.mapped("name"),
            "Origen": self.env["iso.finding.origin"].search([]).mapped("name"),
            "Tipo": self.env["iso.finding.type"].search([]).mapped("name"),
            "Proceso": self.env["iso.finding.process"].search([]).mapped("name"),
        }
        attachment = self.env["ir.attachment"].create(
            {
                "name": "plantilla_hallazgos.xlsx",
                "datas": base64.b64encode(finding_import.template_xlsx(lists)),
                "res_model": self._name, "res_id": self.id,
            },
        )
        return {"type": "ir.actions.act_url", "url": f"/web/content/{attachment.id}?download=true", "target": "self"}

    # ---------------------------------------------------------------- check
    def _lookup(self, model, company):
        """{normalized name: record} of the options of a list offered in `company`."""
        options = self.env[model].search([("company_id", "in", [False, company.id])])
        return {normalize(o.name): o for o in options}

    def _find_user(self, text, cache):
        key = normalize(text)
        if key not in cache:
            cache[key] = self.env["res.users"].search(["|", ("login", "=ilike", text), ("email", "=ilike", text)], limit=1)
        return cache[key]

    def action_check(self):
        """Read the file and report what would be created and what is wrong. Nothing is created."""
        self.ensure_one()
        self._check_admin()
        if not self.file:
            raise UserError(self.env._("Choose a file first."))
        try:
            rows, missing = finding_import.read_rows(base64.b64decode(self.file), self.filename)
        except Exception as error:  # noqa: BLE001 - whatever the parser raises, the user needs a readable message
            raise UserError(self.env._("The file could not be read. Use the template (.xlsx) or a .csv file.")) from error
        if missing:
            raise UserError(self.env._("The file has no column: %s. Download the template.", ", ".join(missing)))
        if not rows:
            raise UserError(self.env._("The file has no rows."))

        companies = {normalize(c.name): c for c in self.env.companies}
        users, lists = {}, {}
        groups = {}
        for row in rows:
            groups.setdefault(normalize(row["ref"]) or f"row-{row['number']}", []).append(row)

        lines, payload = [], []
        for group in groups.values():
            first, errors = group[0], {}

            def fail(row, message, errors=errors):
                errors.setdefault(row["number"], []).append(message)

            for row in group:
                for label in row["bad_dates"]:
                    fail(row, self.env._("%s is not a date (use 31/12/2026).", label))
            if not first["ref"]:
                fail(first, self.env._("Referencia is required."))
            company = companies.get(normalize(first["company"])) if first["company"] else self.env.company
            if not company:
                fail(first, self.env._("Unknown company: %s.", first["company"]))
                company = self.env.company
            category = finding_import.CATEGORIES.get(normalize(first["category"]) or "correctivo")
            if not category:
                fail(first, self.env._("Categoría must be Correctivo or Mejora."))
            if not first["description"]:
                fail(first, self.env._("Descripción is required."))
            vals = {"company": company.id, "category": category, "ref": first["ref"], "description": first["description"],
                    "date": first["date"] and first["date"].isoformat(), "number": first["number"]}
            for key, model in (("origin", "iso.finding.origin"), ("type", "iso.finding.type"), ("process", "iso.finding.process")):
                options = lists.setdefault((model, company.id), self._lookup(model, company))
                required = key == "origin" or category == "corrective"
                if first[key]:
                    option = options.get(normalize(first[key]))
                    if not option:
                        fail(first, self.env._("%s: \"%s\" is not in the list.", COLUMNS[key], first[key]))
                    vals[key] = option.id if option else False
                elif required:
                    fail(first, self.env._("%s is required.", COLUMNS[key]))
            for key, required in (("owner", True), ("analyst", category == "corrective")):
                user = self._find_user(first[key], users) if first[key] else self.env["res.users"]
                if first[key] and not user:
                    fail(first, self.env._("%s: no user with the mail %s.", COLUMNS[key], first[key]))
                elif required and not first[key]:
                    fail(first, self.env._("%s is required.", COLUMNS[key]))
                vals[key] = user.id
            vals["analysis_deadline"] = first["analysis_deadline"] and first["analysis_deadline"].isoformat()
            vals["analysis"], vals["contingency"] = first["analysis"], first["contingency"]
            for row in group[1:]:
                if any(row[key] and normalize(row[key]) != normalize(first[key]) for key in ("description", "origin", "owner")):
                    fail(row, self.env._("This row has the same Referencia as row %s but another finding.", first["number"]))
            actions = []
            for row in group:
                if not (row["action"] or row["action_user"] or row["action_deadline"]):
                    continue
                user = self._find_user(row["action_user"], users) if row["action_user"] else self.env["res.users"]
                if not row["action"]:
                    fail(row, self.env._("Acción is required."))
                if not user:
                    fail(row, self.env._("%s: no user with the mail %s.", COLUMNS["action_user"], row["action_user"] or "-"))
                if not row["action_deadline"]:
                    fail(row, self.env._("%s is required.", COLUMNS["action_deadline"]))
                actions.append({"name": row["action"], "user": user.id,
                                "deadline": row["action_deadline"] and row["action_deadline"].isoformat()})
            if actions and category == "corrective" and not first["analysis"]:
                fail(first, self.env._("A corrective finding needs its Análisis de causa to have actions."))
            vals["actions"] = actions
            exists = first["ref"] and self.env["iso.finding"].sudo().search_count(
                [("import_ref", "=", first["ref"]), ("company_id", "=", company.id)], limit=1,
            )
            for row in group:
                if exists:
                    status, message = "skipped", self.env._("Already imported.")
                elif errors:
                    status = "error"
                    message = " ".join(errors.get(row["number"], [])) or self.env._("Another row of this finding has an error.")
                else:
                    status, message = "ok", self.env._("Finding with %s action(s).", len(actions)) if row is first else ""
                lines.append({"row": row["number"], "ref": row["ref"], "status": status, "message": message})
            if not exists and not errors:
                payload.append(vals)
        self.line_ids.unlink()
        self.write(
            {
                "state": "checked",
                "line_ids": [(0, 0, line) for line in lines],
                "payload": json.dumps(payload),
                "finding_count": len(payload),
                "action_count": sum(len(p["actions"]) for p in payload),
                "skipped_count": len({ln["ref"] for ln in lines if ln["status"] == "skipped"}),
                "error_count": len([ln for ln in lines if ln["status"] == "error"]),
            },
        )
        return self._reopen()

    # ---------------------------------------------------------------- import
    def action_import(self):
        """Create the checked findings through the normal workflow. No mails are sent; to-dos are scheduled."""
        self.ensure_one()
        self._check_admin()
        if self.state != "checked":
            raise UserError(self.env._("Check the file before importing."))
        # `iso_import`: no mail per record (an import would send hundreds) and deadlines may already be past.
        Finding = self.env["iso.finding"].with_context(iso_import=True)
        created = self.env["iso.finding"]
        for vals in json.loads(self.payload or "[]"):
            finding = Finding.with_company(vals["company"]).create(
                {
                    "company_id": vals["company"], "category": vals["category"], "import_ref": vals["ref"],
                    "finding_date": vals["date"] or fields.Date.context_today(self),
                    "origin_id": vals["origin"], "type_id": vals.get("type"), "process_id": vals.get("process"),
                    "description": vals["description"], "owner_id": vals["owner"],
                    "analysis_user_id": vals["analyst"], "analysis_deadline": vals["analysis_deadline"],
                },
            )
            if vals["category"] == "corrective" and vals["analysis"]:
                finding.write({"analysis_summary": vals["analysis"], "contingency_actions": vals["contingency"]})
                finding.action_save_analysis()
            for action in vals["actions"]:
                self.env["iso.finding.action"].with_context(iso_import=True).create(
                    {"finding_id": finding.id, "name": action["name"], "user_id": action["user"],
                     "date_deadline": action["deadline"]},
                )
            finding.sudo().message_post(body=self.env._("Imported from a spreadsheet (reference %s).", vals["ref"]))
            created |= finding
        self.write({"state": "done", "created_finding_ids": [(6, 0, created.ids)], "payload": False})
        return self._reopen()

    def action_view_findings(self):
        """Open the findings this import created."""
        self.ensure_one()
        name = self.env._("Imported findings")
        return {
            "type": "ir.actions.act_window", "name": name, "res_model": "iso.finding",
            "view_mode": "list,form", "domain": [("id", "in", self.created_finding_ids.ids)],
        }

    def _reopen(self):
        return {
            "type": "ir.actions.act_window", "res_model": self._name, "res_id": self.id, "view_mode": "form",
            "target": "new",
        }


class IsoFindingImportLine(models.TransientModel):
    """What the check found in one row of the sheet."""

    _name = "iso.finding.import.line"
    _description = "Import findings: checked row"
    _order = "row, id"

    wizard_id = fields.Many2one("iso.finding.import.wizard", required=True, ondelete="cascade", help="Import being checked.")
    row = fields.Integer(help="Row number in the sheet.")
    ref = fields.Char("Reference", help="Referencia of the finding in the sheet.")
    status = fields.Selection(
        [("ok", "Correct"), ("skipped", "Already imported"), ("error", "Error")], help="Result of the check for this row.",
    )
    message = fields.Char(help="What will be created, or what has to be corrected.")
