import re

from odoo.tests import TransactionCase, tagged

from odoo.addons.iso_sgc.tools import guide


@tagged("post_install", "-at_install", "iso_sgc")
class TestGuide(TransactionCase):
    """The printable guide by role, and that what it names still exists on screen."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_AR")
        cls.env["ir.module.module"]._load_module_terms(["iso_sgc"], ["es_AR"], overwrite=True)
        cls.text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(guide.GUIDE_DIR.glob("*.md")))

    def test_there_is_a_page_for_every_role(self):
        roles = dict(self.env["iso.guide.wizard"]._fields["role"].selection)
        self.assertEqual(set(roles), set(guide.ROLES))
        for role, name in guide.ROLES.items():
            self.assertTrue((guide.GUIDE_DIR / f"{name}.md").is_file(), role)

    def test_the_guide_renders_for_every_role(self):
        user = self.env["res.users"].with_context(no_reset_password=True).create(
            {"name": "guide", "login": "guide_user", "group_ids": [(6, 0, self.env.ref("iso_sgc.group_iso_user").ids)]},
        )
        report = self.env.ref("iso_sgc.action_report_iso_guide")
        for role in guide.ROLES:
            wizard = self.env["iso.guide.wizard"].with_user(user).create({"role": role})
            self.assertEqual(wizard.action_print()["type"], "ir.actions.report")
            html = report.with_user(user)._render_qweb_html(report.report_name, wizard.ids)[0].decode()
            self.assertIn("Mi agenda", html, "every guide starts with what is common to all")
            self.assertIn("<ol>", html)
            self.assertNotIn("**", html, "Markdown marks must not reach the page")
        self.assertIn("Verificar la eficacia", guide.guide_html("owner"))
        self.assertIn("Planificación anual", guide.guide_html("admin"))

    def test_markdown_is_escaped_and_converted(self):
        html = guide.markdown_to_html("# Título\n\nUn <b>texto</b> con **negrita** y *cursiva*.\n\n1. uno\n2. dos\n\n- a\n- b\n")
        self.assertEqual(
            html,
            "<h2>Título</h2>\n<p>Un &lt;b&gt;texto&lt;/b&gt; con <strong>negrita</strong> y <em>cursiva</em>.</p>\n"
            "<ol>\n<li>uno</li>\n<li>dos</li>\n</ol>\n<ul>\n<li>a</li>\n<li>b</li>\n</ul>",
        )

    def test_the_menus_the_guide_names_exist(self):
        """A renamed or removed menu must be fixed in the guide too: the guide names them as *ISO SGC → … → …*."""
        menus = self.env["ir.ui.menu"].with_context(lang="es_AR").search([("id", "child_of", self.env.ref("iso_sgc.menu_iso_root").id)])
        real = {menu.complete_name.replace("/", " → ").replace("  ", " ") for menu in menus}
        named = set(re.findall(r"\*(ISO SGC → [^*]+)\*", self.text))
        self.assertGreater(len(named), 10)
        self.assertFalse(named - real, f"menus named in the guide that do not exist: {sorted(named - real)}")

    def test_the_buttons_the_guide_names_exist(self):
        """Buttons are written in bold; the ones listed here are checked against the Spanish translation."""
        translated = set()
        for view in self.env["ir.ui.view"].with_context(lang="es_AR").search([("model", "like", "iso.")]):
            translated |= set(re.findall(r'<button[^>]*string="([^"]+)"', view.arch))
        for button in ("Guardar análisis", "Eficaz", "No eficaz", "Abrir hallazgo vinculado", "Cerrar sin hallazgo nuevo",
                       "Finalizar", "Cancelar", "Rechazar", "Aprobar", "Revisar mi área", "Crear acción",
                       "Crear planificación anual", "Crear planificación", "Ver calendario", "Agregar una tarea",
                       "Imprimir avance", "Enviar avance por mail", "Descargar plantilla", "Verificar",
                       "Importar las correctas", "Ver liberación especial", "Confirmar recepción (Posventa)", "Reabrir"):
            self.assertIn(f"**{button}", self.text, f"the guide no longer mentions {button}")
            self.assertIn(button, translated, f"the button {button} named in the guide does not exist")
