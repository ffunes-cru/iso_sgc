from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from .common import finding_options
from odoo.addons.iso_sgc.tools.catalog_migration import migrate_free_text


@tagged("post_install", "-at_install", "iso_sgc")
class TestFindingCatalog(TransactionCase):
    """Origin, type and process of a finding are dropdowns managed by the ISO administrators."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "ISO catalog B"})

        def mkuser(login, group, companies):
            return cls.env["res.users"].with_context(no_reset_password=True).create(
                {
                    "name": login, "login": login, "email": f"{login}@example.com",
                    "group_ids": [(6, 0, cls.env.ref(group).ids)],
                    "company_id": companies[0].id, "company_ids": [(6, 0, companies.ids)],
                },
            )

        cls.user_a = mkuser("cat_user_a", "iso_sgc.group_iso_user", cls.company_a)
        cls.user_b = mkuser("cat_user_b", "iso_sgc.group_iso_user", cls.company_b)
        cls.admin = mkuser("cat_admin", "iso_sgc.group_iso_admin", cls.company_a | cls.company_b)
        cls.Origin = cls.env["iso.finding.origin"]

    # ------------------------------------------------------------ who manages the lists
    def test_only_administrators_manage_the_options(self):
        for model in ("iso.finding.origin", "iso.finding.type", "iso.finding.process"):
            with self.assertRaises(AccessError):
                self.env[model].with_user(self.user_a).create({"name": "Nuevo"})
            option = self.env[model].with_user(self.admin).create({"name": "Nuevo"})
            with self.assertRaises(AccessError):
                option.with_user(self.user_a).name = "Otro"
            with self.assertRaises(AccessError):
                option.with_user(self.user_a).unlink()
            option.with_user(self.admin).unlink()

    def test_the_form_does_not_offer_to_create_options(self):
        arch = self.env["iso.finding"].get_view(view_type="form")["arch"]
        for field in ("origin_id", "type_id", "process_id"):
            self.assertRegex(arch, rf'<field name="{field}"[^>]*no_create')

    # ------------------------------------------------------------ multi-company
    def test_an_option_of_a_company_is_offered_only_there(self):
        shared = self.Origin.create({"name": "Para todas"})
        only_b = self.Origin.create({"name": "Solo B", "company_id": self.company_b.id})
        seen_a = self.Origin.with_user(self.user_a).search([])
        seen_b = self.Origin.with_user(self.user_b).search([])
        self.assertIn(shared, seen_a)
        self.assertIn(shared, seen_b)
        self.assertNotIn(only_b, seen_a)
        self.assertIn(only_b, seen_b)

    def test_a_finding_cannot_use_an_option_of_another_company(self):
        only_b = self.Origin.create({"name": "Solo B", "company_id": self.company_b.id})
        vals = {**finding_options(self.env), "description": "d", "company_id": self.company_a.id}
        with self.assertRaises(UserError):
            self.env["iso.finding"].create({**vals, "origin_id": only_b.id})
        self.env["iso.finding"].create({**vals, "company_id": self.company_b.id, "origin_id": only_b.id})

    # ------------------------------------------------------------ rules of the lists
    def test_the_same_text_is_not_offered_twice(self):
        self.Origin.create({"name": "Repetido"})
        with self.assertRaises(ValidationError):
            self.Origin.create({"name": "Repetido"})
        with self.assertRaises(ValidationError):
            self.Origin.create({"name": "Repetido", "company_id": self.company_b.id})
        # The same text in two different companies is fine.
        self.Origin.create({"name": "Por empresa", "company_id": self.company_a.id})
        self.Origin.create({"name": "Por empresa", "company_id": self.company_b.id})

    def test_corrective_findings_need_type_and_process(self):
        vals = {**finding_options(self.env), "description": "d"}
        for missing in ("type_id", "process_id"):
            with self.assertRaises(ValidationError):
                self.env["iso.finding"].create({**vals, missing: False})
        self.env["iso.finding"].create({**vals, "category": "improvement", "type_id": False, "process_id": False})

    def test_used_and_system_options_cannot_be_deleted(self):
        used = self.Origin.create({"name": "En uso"})
        finding = self.env["iso.finding"].create({**finding_options(self.env), "description": "d", "origin_id": used.id})
        self.assertEqual(used.finding_count, 1)
        with self.assertRaises(Exception), self.cr.savepoint(), mute_logger("odoo.sql_db"):  # noqa: B017 - foreign key
            used.unlink()
        used.active = False
        self.assertEqual(finding.origin_id, used, "archiving keeps the option on the findings that use it")
        system = self.env.ref("iso_sgc.finding_process_other")
        with self.assertRaises(UserError):
            system.unlink()
        system.name = "Otros procesos"  # renaming is allowed

    # ------------------------------------------------------------ migration from free text
    def test_migration_keeps_every_text_as_it_was(self):
        """Each distinct text becomes an option; an existing option with the same text is reused, never merged."""
        Finding = self.env["iso.finding"]
        known = self.env.ref("iso_sgc.finding_origin_supplier")
        f1, f2, f3 = (Finding.create({**finding_options(self.env), "description": d}) for d in "abc")
        self.cr.execute("ALTER TABLE iso_finding ADD COLUMN origin varchar, ADD COLUMN type varchar, ADD COLUMN process varchar")
        self.cr.execute("ALTER TABLE iso_audit_line ADD COLUMN process varchar")
        # As during the module update: the new column exists but is still empty.
        self.cr.execute("ALTER TABLE iso_finding ALTER COLUMN origin_id DROP NOT NULL")
        self.cr.execute("UPDATE iso_finding SET origin_id = NULL, type_id = NULL, process_id = NULL WHERE id IN %s",
                        ((f1 | f2 | f3)._ids,))
        rows = [
            (f1.id, known.name, "Tipo libre", "Depósito"),
            (f2.id, "auditoria interna", "Tipo libre", " Depósito "),
            (f3.id, "Auditoria Interna", None, ""),
        ]
        for fid, origin, type_, process in rows:
            self.cr.execute("UPDATE iso_finding SET origin = %s, type = %s, process = %s WHERE id = %s",
                            (origin, type_, process, fid))
        with mute_logger("odoo.addons.iso_sgc.tools.catalog_migration"):  # it reports what it created
            created = migrate_free_text(self.env)

        self.assertEqual(f1.origin_id, known, "an option with exactly that text is reused")
        self.assertEqual(f2.origin_id.name, "auditoria interna")
        self.assertEqual(f3.origin_id.name, "Auditoria Interna", "different spellings are not merged")
        self.assertEqual(f1.type_id, f2.type_id)
        self.assertEqual(f1.process_id, f2.process_id, "only surrounding spaces are ignored")
        self.assertFalse(f3.type_id or f3.process_id)
        self.assertEqual(sorted(created["iso.finding.origin"]), ["Auditoria Interna", "auditoria interna"])
        self.assertEqual(created["iso.finding.process"], ["Depósito"])
        self.cr.execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_name IN ('iso_finding', 'iso_audit_line') "
            "AND column_name IN ('origin', 'type', 'process')",
        )
        self.assertEqual(self.cr.fetchone()[0], 0, "the old text columns are dropped")
        self.assertFalse(migrate_free_text(self.env), "running it again changes nothing")
