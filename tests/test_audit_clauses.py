from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

from odoo.addons.iso_sgc.tools.clause_migration import migrate_clause_text


@tagged("post_install", "-at_install", "iso_sgc")
class TestAuditClauses(TransactionCase):
    """Clauses are written once and each audit process picks the ones that apply to it."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Clause = cls.env["iso.audit.clause"]
        cls.Process = cls.env["iso.audit.process"]

        def mkuser(login, group):
            return cls.env["res.users"].with_context(no_reset_password=True).create(
                {"name": login, "login": login, "email": f"{login}@example.com",
                 "group_ids": [(6, 0, cls.env.ref(group).ids)]},
            )

        cls.user = mkuser("clause_user", "iso_sgc.group_iso_user")
        cls.admin = mkuser("clause_admin", "iso_sgc.group_iso_admin")

    def test_installed_processes_share_their_clauses(self):
        processes = self.Process.search([])
        self.assertEqual(len(processes), 12)
        self.assertTrue(all(processes.mapped("clause_ids")), "every installed process has its clauses")
        shared = self.Clause.search([("name", "=", "Requisito 7.1.5")])
        self.assertEqual(len(shared), 1, "a clause used by several processes is one record")
        self.assertEqual(len(shared.process_ids), 3)
        part = self.env.ref("iso_sgc.audit_clause_02")
        self.assertEqual(part.parent_id, self.env.ref("iso_sgc.audit_clause_01"))

    def test_editing_a_clause_changes_it_for_every_process(self):
        shared = self.Clause.search([("name", "=", "Requisito 7.1.5")])
        shared.with_user(self.admin).name = "7.1.5 Recursos de seguimiento y medición"
        for process in shared.process_ids:
            self.assertIn("7.1.5 Recursos de seguimiento y medición", process.clause_ids.mapped("name"))

    def test_only_administrators_edit_clauses_and_processes(self):
        clause = self.Clause.with_user(self.admin).create({"name": "9.9 Nueva"})
        process = self.Process.search([], limit=1)
        self.assertTrue(self.Clause.with_user(self.user).search([("id", "=", clause.id)]), "users read them")
        with self.assertRaises(AccessError):
            clause.with_user(self.user).name = "x"
        with self.assertRaises(AccessError):
            self.Clause.with_user(self.user).create({"name": "y"})
        with self.assertRaises(AccessError):
            process.with_user(self.user).clause_ids = [(4, clause.id)]
        process.with_user(self.admin).clause_ids = [(4, clause.id)]
        self.assertIn(process, clause.process_ids)

    def test_a_clause_is_not_repeated_nor_part_of_itself(self):
        a = self.Clause.create({"name": "A"})
        b = self.Clause.create({"name": "B", "parent_id": a.id})
        with self.assertRaises(ValidationError):
            a.parent_id = b
        with self.assertRaises(IntegrityError), self.cr.savepoint(), mute_logger("odoo.sql_db"):
            self.Clause.create({"name": "A"})

    def test_the_form_picks_clauses_without_creating_them(self):
        arch = self.Process.get_view(view_type="form")["arch"]
        self.assertRegex(arch, r'<field name="clause_ids"[^>]*no_create')

    def test_an_audit_task_shows_the_clauses_of_its_process(self):
        process = self.Process.search([], limit=1)
        calendar = self.env["iso.calendar"].create({"name": "Plan", "year": 2030})
        task = self.env["iso.calendar.task"].create(
            {"calendar_id": calendar.id, "name": "Auditoría", "user_id": self.user.id, "date_deadline": "2030-03-31",
             "is_audit": True, "audit_process_id": process.id},
        )
        self.assertEqual(task.with_user(self.user).process_clause_ids, process.clause_ids)

    def test_migration_from_text(self):
        known = self.env.ref("iso_sgc.audit_clause_01")
        p1, p2 = self.Process.create([{"name": "P1"}, {"name": "P2"}])
        self.cr.execute("ALTER TABLE iso_audit_process ADD COLUMN clauses text")
        self.cr.execute(
            "UPDATE iso_audit_process SET clauses = %s WHERE id = %s",
            (f"{known.name}\n10.2 No conformidad\n  10.2.1 Reaccionar\n\n", p1.id),
        )
        self.cr.execute("UPDATE iso_audit_process SET clauses = %s WHERE id = %s", ("10.2 No conformidad", p2.id))
        with mute_logger("odoo.addons.iso_sgc.tools.clause_migration"):
            created = migrate_clause_text(self.env)
        self.assertEqual(created, ["10.2 No conformidad", "10.2.1 Reaccionar"])
        self.assertEqual(
            p1.clause_ids.sorted("id").mapped("name"), [known.name, "10.2 No conformidad", "10.2.1 Reaccionar"],
        )
        self.assertEqual(p2.clause_ids, p1.clause_ids.filtered(lambda c: c.name == "10.2 No conformidad"),
                         "the same text in two processes is one clause")
        part = p1.clause_ids.filtered(lambda c: c.name == "10.2.1 Reaccionar")
        self.assertEqual(part.parent_id.name, "10.2 No conformidad")
        self.assertEqual(migrate_clause_text(self.env), [], "the column is gone: running again does nothing")
