import re
from pathlib import Path

from odoo.tests import TransactionCase, tagged

GUIDE_DIR = Path(__file__).resolve().parent.parent / "docs" / "guia"


@tagged("post_install", "-at_install", "iso_sgc")
class TestGuide(TransactionCase):
    """What the user guide by role (docs/guia/) names still exists on screen."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env["res.lang"]._activate_lang("es_AR")
        cls.env["ir.module.module"]._load_module_terms(["iso_sgc"], ["es_AR"], overwrite=True)
        cls.text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(GUIDE_DIR.glob("*.md")))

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
