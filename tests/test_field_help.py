from odoo import models
from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "iso_sgc")
class TestFieldHelp(TransactionCase):
    def test_every_field_has_a_tooltip(self):
        """Every field the module defines explains itself: models, wizards, mixins and configuration.

        A new field without `help=` fails here. Its Spanish text is then required by tests/test_translation.py.
        """
        missing = []
        for name, model in self.env.registry.items():
            for field_name, field in model._fields.items():
                if field._module != "iso_sgc" or field_name in models.MAGIC_COLUMNS or field_name == "display_name":
                    continue
                if not (field.help or "").strip():
                    missing.append(f"{name}.{field_name}")
        self.assertFalse(missing, f"{len(missing)} fields without help: {', '.join(sorted(missing))}")
