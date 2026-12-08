# Operación

## Instalar y actualizar

El módulo se agrega al `addons_path` del Odoo existente (en esta máquina, un enlace simbólico en
`~/odoo_sv/odoo/addons/iso_sgc`).

```bash
./odoo-bin -d <base> -i iso_sgc --stop-after-init      # primera vez
./odoo-bin -d <base> -u iso_sgc --stop-after-init      # después de cada cambio (y reiniciar el servidor)
```

Luego dar el grupo **ISO SGC / Usuario** a cada persona y **Administrador** a Calidad.
Las cinco empresas del grupo deben existir como `res.company` en la misma base; el aislamiento entre ellas es automático.

## Comandos frecuentes

| Qué | Comando |
|---|---|
| Correr todos los tests (base descartable, puerto libre, ~2 min) | `./scripts/test-odoo.sh` |
| Capturas de pantalla (Chrome headless; `ISO_LANG=es_AR` para español) | `./scripts/screens.sh ./capturas` |
| Actualizar traducciones | `./scripts/i18n.sh pot` y `./scripts/i18n.sh update` |
| Regenerar la referencia generada | `./scripts/docs.sh` |
| Armar el sitio de documentación (en `site/`) | `./scripts/docs.sh sitio` |
| Ver el sitio mientras se escribe | `./scripts/docs.sh servir` |
| Lint con la configuración de Odoo | `ruff check --config ~/odoo_sv/odoo/ruff.toml addons/iso_sgc` |

`ODOO_DIR` apunta al checkout de Odoo (por defecto `~/odoo_sv/odoo`). Los scripts usan bases descartables
(`iso_sgc_*_<pid>`) y las borran al terminar.

El script de tests **falla también por advertencias** del propio módulo (APIs obsoletas, errores de lint de vistas,
etiquetas duplicadas).

## Tests de propiedades (Hypothesis)

`tests/test_propiedades.py` arma secuencias al azar de operaciones sobre hallazgos, liberaciones, solicitudes de
cambio y tareas, con usuarios que a veces no son los que corresponden, y después de cada paso verifica los
invariantes del módulo (por ejemplo: un hallazgo cerrado no tiene acciones ni actividades pendientes; una operación
rechazada no cambia nada). Si una secuencia rompe un invariante, muestra la más corta que lo rompe.

- Hypothesis no es dependencia del módulo: sin él, el test se saltea. El CI lo instala y lo exige.
- Local: `pip install hypothesis` en el entorno de Odoo, o en una carpeta aparte y `PYTHONPATH=<carpeta>`.
- `ISO_HYPOTHESIS_EXAMPLES` (por defecto 60, cerca de un minuto y medio) cambia la cantidad de secuencias; `ISO_HYPOTHESIS_RANDOM=1` las hace
  distintas en cada corrida (por defecto son siempre las mismas, para que el CI no falle un día sí y otro no).
- Al agregar un estado o una acción a un flujo: sumar la transición y la regla en ese archivo.

## Traducciones

Los textos se escriben en inglés y el español vive en `i18n/es_AR.po`. Al agregar o cambiar un texto:

1. `./scripts/i18n.sh pot` — regenera `iso_sgc.pot`.
2. `./scripts/i18n.sh update` — regenera `es_AR.po` conservando lo traducido; lo nuevo queda vacío.
3. Traducir las entradas vacías (vocabulario: *Hallazgo, Acción, Liberación especial, Solicitud de cambio, Planificación, Firma, Revisión sectorial*).
4. Correr los tests: `test_translation` falla si falta alguna entrada, si no coinciden los `%s`/HTML, o si el `.pot`/`.po` quedó viejo.

> Escribir siempre `self.env._("texto")`. Con un alias (`t = self.env._`) el extractor **no** ve los textos.

## Actualizar a 19.0.1.1.0 (origen, tipo y proceso como desplegables)

`-u iso_sgc` convierte los textos libres en opciones (`migrations/19.0.1.1.0`) y borra las columnas de texto.
El log lista las opciones que se crearon a partir de textos que no estaban en las listas; revisarlas en
Configuración (la columna *Hallazgos* dice cuántos usan cada una).

## Correo y notificaciones

- Las **actividades** (tareas en la agenda y en el reloj de Odoo) funcionan sin correo.
- **Mails de los hallazgos y de las solicitudes de cambio** (plantillas en `data/iso_mail_templates.xml`, editables en
  `Ajustes → Técnico → Plantillas de correo`):

  | Cuándo | A quién |
  |---|---|
  | Se carga un hallazgo | Al dueño, como confirmación (también si lo cargó otra persona) |
  | Se asigna o se cambia el responsable del análisis | Al nuevo responsable |
  | Se crea una acción o se cambia su responsable | Al nuevo responsable |
  | Se termina de verificar la eficacia de las acciones | Al dueño, si la cargó otra persona |
  | El hallazgo arranca de nuevo porque ninguna acción fue eficaz | Al responsable del análisis |
  | Una solicitud de cambio se envía a revisión, o se reasigna un revisor | A cada revisor de área (al nuevo, si se reasigna) |

  Cada mail sale una sola vez y en el idioma de quien lo recibe. No se avisa a quien se asignó algo a sí mismo, ni
  al dueño de los hallazgos que crean solas las liberaciones especiales y las solicitudes de cambio. Reemplazan a
  los avisos genéricos de Odoo («Se le asignó…»), que para estas tareas ya no se envían.
- Los **correos** (asignaciones, resoluciones, avisos) requieren un servidor saliente (`Ajustes → Técnico → Servidores de correo saliente`).
  Sin él, Odoo encola los correos y quedan sin enviar.
- Los **recordatorios de vencimiento** salen solos cada mañana (tarea programada *ISO SGC: recordatorios de
  vencimiento por correo*, en `Ajustes → Técnico → Acciones planificadas`, donde se cambia la hora o se apaga):

  | Qué se recuerda | A quién | Mientras |
  |---|---|---|
  | El análisis de causas de un hallazgo | Al responsable del análisis | El hallazgo está pendiente de análisis |
  | Una acción | A su responsable | La acción está pendiente y el hallazgo espera acciones |
  | Una tarea de la planificación | A su responsable | La tarea no está finalizada |

  Se avisa **un mes antes** de la fecha límite, **tres días antes**, **el mismo día** y, una vez vencida, **cada
  semana** (la regla está en `tools/reminders.py`). Cada aviso sale una sola vez: lo enviado queda en
  *ISO SGC → Configuración → Recordatorios enviados*. Si se cambia la fecha límite, los avisos empiezan de nuevo
  para la fecha nueva. A quien no tiene correo cargado no se le avisa, y el aviso queda pendiente hasta que lo tenga.

## Migración desde la app anterior

El histórico de la app original (hallazgos, acciones, liberaciones, solicitudes de cambio y planificaciones) se
carga con dos scripts de `scripts/migracion/`: uno exporta de Firestore a una carpeta privada y el otro la importa
en Odoo **con los estados que tenía cada cosa**, sin mandar correos. Tiene simulación previa y se puede repetir.
Los pasos, las equivalencias y qué pasa con las personas que no son usuarios de Odoo están en el
[README de la migración](https://github.com/ffunes-cru/iso_sgc/blob/main/scripts/migracion/README.md).

No confundir con *Configuración → Importar hallazgos*, que carga planillas y sólo crea hallazgos abiertos.

## Documentación generada

`docs/referencia.md` se genera desde Odoo (`scripts/docs.sh`) y `test_documentacion` falla si quedó desactualizado.
## Sitio de documentación (MkDocs)

Toda la documentación está en `docs/` y se publica como un sitio con MkDocs y el tema Material (`mkdocs.yml`):
la guía de uso por rol, los flujos con sus diagramas, la operación y la referencia generada.

- `./scripts/docs.sh sitio` lo arma en `site/` (no se versiona). Se puede abrir `site/index.html` directo del disco.
- `./scripts/docs.sh servir` lo muestra en `http://127.0.0.1:8000` y se actualiza al guardar.
- El **CI** lo arma en cada push con `--strict` (un enlace roto entre páginas hace fallar el job `docs`) y lo deja
  como artefacto `documentacion`, descargable desde la corrida.
- **Publicación:** cada push a `main` que toca `docs/` o `mkdocs.yml` publica el sitio en
  <https://ffunes-cru.github.io/iso_sgc/> (GitHub Pages, flujo `.github/workflows/docs.yml`). También se puede
  lanzar a mano desde la pestaña *Actions*. Tarda un par de minutos.
- **Sin internet:** `site/` es una carpeta de archivos estáticos que no pide nada a la red (el plugin `privacy`
  baja las fuentes y Mermaid al armarlo). Si hace falta en la red interna, alcanza con copiarla detrás del mismo
  proxy que Odoo.
- Al agregar una página, sumarla al `nav` de `mkdocs.yml`: una página fuera de la navegación hace fallar el build.

Doxygen se retiró: la referencia de modelos, campos y permisos es `referencia.md`, generada desde el propio Odoo.

## Problemas comunes

| Síntoma | Causa y solución |
|---|---|
| "No tiene permiso para acceder a ISO …" | Falta el grupo *ISO SGC / Usuario*. |
| No veo una auditoría | Solo la ven administradores, su responsable y con quienes se compartió. |
| Un botón no aparece | Depende del estado y de quién eres; ver [flujos](flujos.md). |
| Falla el test de traducción | Hay textos nuevos sin traducir: ver [Traducciones](#traducciones). |
| Falla `test_referencia_actualizada` | Cambió un modelo, campo, permiso o botón: `./scripts/docs.sh` y commitear. |
| `Port 8069 is in use` al probar | Usar siempre `scripts/test-odoo.sh` (elige un puerto libre). |
| La actividad desapareció pero el ítem sigue pendiente | Alguien marcó "Hecho" la actividad a mano. El ítem sigue pendiente en su tablero; completarlo con el botón del flujo. |
