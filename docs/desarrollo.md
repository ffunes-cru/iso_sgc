# Comandos, tests y traducciones

Lo que se usa todos los días al cambiar el módulo. Los scripts están en `scripts/` y no tocan ninguna base real:
usan bases descartables (`iso_sgc_*_<pid>`) y las borran al terminar.

## Comandos frecuentes

| Qué | Comando |
|---|---|
| Correr todos los tests (puerto libre, unos 2 minutos) | `./scripts/test-odoo.sh` |
| Capturas de pantalla (`ISO_LANG=es_AR` para español) | `./scripts/screens.sh ./capturas` |
| Actualizar traducciones | `./scripts/i18n.sh pot` y `./scripts/i18n.sh update` |
| Regenerar la referencia generada | `./scripts/docs.sh` |
| Armar el sitio de documentación | `./scripts/docs.sh sitio` |
| Ver el sitio mientras se escribe | `./scripts/docs.sh servir` |
| Lint con la configuración de Odoo | `ruff check --config ~/odoo_sv/odoo/ruff.toml addons/iso_sgc` |

`ODOO_DIR` apunta al checkout de Odoo (por defecto `~/odoo_sv/odoo`), donde el módulo se agrega al `addons_path`
con un enlace simbólico en `addons/iso_sgc`. Las capturas necesitan Chrome.

El script de tests falla también por advertencias del propio módulo: APIs obsoletas, errores de lint de vistas,
etiquetas duplicadas.

## Tests de propiedades (Hypothesis)

[tests/test_propiedades.py](../tests/test_propiedades.py) arma secuencias al azar de operaciones sobre hallazgos,
liberaciones, solicitudes de cambio y tareas, con usuarios que a veces no son los que corresponden. Después de
cada paso verifica los invariantes del módulo: por ejemplo, que un hallazgo cerrado no tenga acciones ni
actividades pendientes, o que una operación rechazada no cambie nada. Si una secuencia rompe un invariante,
muestra la más corta que lo rompe.

El mismo archivo prueba dos cosas más:

- **Recordatorios de vencimiento.** Dentro de las secuencias, la tarea diaria corre en días que solo avanzan, a
  veces después de que alguien movió una fecha límite. Cada aviso tiene que ser para el responsable de algo que
  todavía lo espera, en el hito de ese día y una sola vez; y lo que vencía ese día no puede quedar sin avisar.
  Qué cuenta como "todavía lo espera" está escrito de nuevo en el test (`STILL_WAITING`), a propósito: si deja de
  coincidir con `_reminder_domain` del modelo, el test falla.
- **Importador del histórico.** Un segundo test le da exportaciones inventadas con hallazgos y acciones en
  cualquier combinación de estados, también las que la app original no debería haber dejado. Comprueba que
  nada se pierda sin aviso, que no salga ningún correo, que lo cerrado no quede pendiente de nadie, que volver
  a correrlo no cambie nada y que el próximo hallazgo no repita un número.

- Hypothesis no es dependencia del módulo: sin él, el test se saltea. El CI lo instala y lo exige.
- Local: `pip install hypothesis` en el entorno de Odoo, o en una carpeta aparte y `PYTHONPATH=<carpeta>`.
- `ISO_HYPOTHESIS_EXAMPLES` cambia la cantidad de secuencias (por defecto 90, unos dos minutos y medio) y de
  exportaciones para el importador (por defecto 60, unos segundos).
- `ISO_HYPOTHESIS_RANDOM=1` las hace distintas en cada corrida. Por defecto son siempre las mismas, para que el
  CI no falle un día sí y otro no.
- Al agregar un estado o una acción a un flujo, sumar la transición y la regla en ese archivo.
- Al agregar un modelo con recordatorios, sumarlo a `STILL_WAITING`.

## Traducciones

Los textos se escriben en inglés y el español vive en `i18n/es_AR.po`. Al agregar o cambiar un texto:

1. Regenerar `iso_sgc.pot` con `./scripts/i18n.sh pot`.
2. Actualizar `es_AR.po` con `./scripts/i18n.sh update`. Conserva lo traducido; lo nuevo queda vacío. Necesita
   `msgmerge` (paquete `gettext`).
3. Traducir las entradas vacías. Vocabulario: *Hallazgo, Acción, Liberación especial, Solicitud de cambio,
   Planificación, Firma, Revisión sectorial*.
4. Correr los tests. `test_translation` falla si falta alguna entrada, si no coinciden los `%s` o el HTML, o si
   el `.pot` o el `.po` quedaron viejos.

:::{important}
Escribir siempre `self.env._("texto")`. Con un alias (`t = self.env._`) el extractor no ve los textos.
:::

## Documentación generada

`docs/referencia.md` lo genera [tools/documentacion.py](../tools/documentacion.py) desde el propio Odoo, con
`./scripts/docs.sh`. `test_documentacion` falla si quedó desactualizado. El sitio completo se explica en
[Sitio de documentación](sitio.md).

## Problemas comunes

| Síntoma | Qué hacer |
|---|---|
| Falla el test de traducción | Hay textos nuevos sin traducir: ver [Traducciones](#traducciones). |
| Falla `test_referencia_actualizada` | Cambió un modelo, campo, permiso o botón: correr `./scripts/docs.sh` y commitear. |
| `Port 8069 is in use` al probar | Usar siempre `scripts/test-odoo.sh`, que elige un puerto libre. |
| Conflicto en un archivo generado | Ver [Resolver conflictos de merge](conflictos.md). |
