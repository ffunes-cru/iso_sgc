# Pedidos validados con el cliente (módulo `iso_sgc`)

> **Registro histórico.** Cuenta qué se pidió en la revisión de noviembre de 2026 y cómo se resolvió cada punto.
> Lo que está pendiente hoy no se anota acá: se sigue en los
> [issues del repositorio](https://github.com/ffunes-cru/iso_sgc/issues).

Los siete puntos quedaron resueltos. Debajo de la tabla está, para cada uno, el pedido original y el plan con el
que se encaró; el detalle de lo que se hizo está en el issue.

Lo que ya existe (ver `docs/flujos.md` del módulo): hallazgo con análisis de causa, acciones, verificación de eficacia,
multiempresa por `company_id`, actividades (to-dos) para responsables, liberación especial con 4 áreas + Posventa.

## Resumen

| # | Punto | Estado | Issue |
|---|---|---|---|
| 1 | Origen, tipo y proceso como desplegables (modelos); multiempresa | **Hecho** (#1): `origin_id`, `type_id` y `process_id` son desplegables | #1 |
| 2 | Mails: confirmar carga exitosa y avisar al asignado | **Hecho** (#2); falta configurar el mail saliente del servidor | #2 |
| 3 | Adjuntos, Google Sheet, diagramas, hojas de cálculo de Odoo | **Hecho** (#3): adjuntos y enlaces; hojas de cálculo de Odoo postergadas | #3 |
| 4 | Análisis de causa: el responsable lo define y asigna quién hace las acciones; el dueño solo asigna | **Hecho** (#4): solo el responsable del análisis lo escribe y lo guarda | #4 |
| 5 | Eficacia: avisar al dueño; si no es eficaz, reiniciar; si hay mezcla, decidir si abrir hallazgo nuevo | **Hecho** (#5): reinicio sin límite y decisión del dueño en el caso mixto | #5 |
| 6 | Acción de mejora: el responsable confirma o rechaza la ejecución | **Hecho** (#6): el flujo de acciones ya lo cubría; un rechazo cierra la mejora como *rechazada* | #6 |
| 7 | Liberación especial: desde la agenda, llevar a la liberación; un rechazo termina el flujo y cancela las acciones | **Hecho** (#7): se llega desde la agenda y el rechazo cancela las acciones pendientes | #7 |

## 1. Desplegables de origen, tipo y proceso (y multiempresa)

**Pedido:** modelos para origen, procesos y tipo de hallazgo, todos como desplegables; multiempresa.

**Hecho en la versión 19.0.1.1.0.** Tres listas independientes (`iso.finding.origin`, `iso.finding.type`,
`iso.finding.process`), cargadas con las opciones de la app original. El proceso del hallazgo es una lista propia:
son los sectores que generan el desvío, no los procesos de auditoría de la planificación. Al actualizar, cada texto
libre que ya existía pasa a ser una opción **tal cual estaba escrito** (no se unifican variantes): quedan en
Configuración, con la cantidad de hallazgos que usa cada una, para revisarlas caso por caso.

**Antes:** `iso.finding` guardaba `origin`, `type` y `process` como `Char` libre (Q4 del PLAN lo dejó así "por ahora").

**Plan**
1. Tres modelos simples: `iso.finding.origin`, `iso.finding.type`, `iso.process` (el de proceso ya existe como `iso_audit_process.py`: ver si se reutiliza). Campos: `name`, `active`, `company_id` (vacío = todas las empresas), `sequence`.
2. Regla multiempresa estándar (`company_id` vacío o dentro de las empresas permitidas del usuario).
3. Cambiar los tres `Char` por `Many2one`. Migrar los valores libres existentes a registros (script en `migrations/`), sin perder ninguno.
4. Vistas: `options="{'no_create': True}"` para el usuario común; crear y editar solo el administrador ISO (menú de configuración).
5. Seguir exigiendo tipo y proceso en los correctivos (`_check_corrective_fields`).
6. Tests: la lista depende de la empresa; un usuario no ve registros de otra empresa; la migración conserva los valores.

**Decidido:** el tipo no depende del origen; son listas independientes.

## 2. Mails

**Pedido:** mail que confirma que la carga fue exitosa y mail a la persona asignada.

**Hoy:** chatter y actividades; las notificaciones por mail dependen de un servidor de correo que en el servidor local no hay (Q3).

**Plan**
1. Plantillas `mail.template` (en español): *hallazgo cargado* (al dueño: confirma la carga) y *tarea asignada* (al analista y a cada responsable de acción).
2. Enviar desde `create` del hallazgo, desde el cambio de `analysis_user_id` y desde la creación de la acción, con `message_post_with_source` o `send_mail`.
3. Que un cambio de asignado avise al nuevo (no al anterior).
4. Configurar `ir.mail_server` en producción antes de probar (bloqueante, ver Q3).
5. Tests con `mail.mail` en cola: a quién llega cada mail y que no se duplique al guardar de nuevo.

## 3. Adjuntos, Google Sheet, diagramas y hojas de cálculo de Odoo

**Pedido:** añadir adjuntos, Google Sheet, diagramas; evaluar las hojas de cálculo de Odoo.

**Hecho (PR #27):** panel de adjuntos en el hallazgo y en la acción, enlace a Google Sheet y enlace a un diagrama.

**Hojas de cálculo de Odoo: evaluadas y postergadas** (decisión del 30/11/2026). En Community no hay una hoja de
cálculo editable oficial: `spreadsheet` / `documents_spreadsheet` es de Enterprise. La alternativa es
`spreadsheet_oca` (OCA), que ya se usa en el cotizador. Sumarla acá agrega una dependencia OCA al módulo, y hoy el
enlace a la planilla cubre el uso. Queda sin implementar; se retoma si aparece una necesidad concreta de editar la
planilla dentro de Odoo.

**Plan**
1. **Adjuntos:** ya hay `mail.thread`, así que el chatter acepta archivos. Falta un panel de adjuntos visible en la ficha del hallazgo y de la acción, y probar que los permisos siguen a la regla del registro.
2. **Google Sheet:** campo de enlace (`Char` con validación de URL) por ahora; la exportación a Sheets es M5 (D3/D4).
3. **Diagramas:** adjuntar imagen o PDF; evaluar un diagrama editable (por ejemplo diagrams.net por enlace).
4. **Hojas de cálculo de Odoo:** evaluar. El módulo `spreadsheet` / `documents_spreadsheet` es Enterprise; en Community la alternativa es `spreadsheet_oca` (OCA). Ver `docs/MANTENIBILIDAD.md` antes de sumar una dependencia OCA (el PLAN §5 prefiere no depender de OCA).
5. Entregable de la evaluación: una página con la decisión y el costo, antes de implementar.

## 4. Análisis de causa

**Pedido:** lo hace el responsable. Cuando lo carga, se pueden cargar las acciones correctivas, y el hallazgo no termina hasta que se hagan. El responsable del análisis define el análisis y **quién tiene las acciones**. El dueño solo asigna, no completa.

**Hoy:** `action_save_analysis` permite al admin, al dueño **y** al analista. Las acciones las agrega `_planner()` (el analista en correctivos). El estado `pending_action` ya no se cierra hasta terminar las acciones.

**Plan**
1. Quitar al dueño de `action_save_analysis`: solo el responsable del análisis (y el admin).
2. El dueño asigna el responsable del análisis y la fecha límite, y nada más sobre el análisis (revisar `PROTECTED_FIELDS` y la regla de escritura para que no edite `analysis_summary`).
3. Confirmar en la UI que las acciones solo se pueden agregar tras guardar el análisis (hoy lo garantiza el estado).
4. Tests: el dueño no puede guardar el análisis ni agregar acciones; el analista sí.
5. Actualizar `docs/flujos.md` (la tabla dice que el dueño puede guardar el análisis).

## 5. Eficacia y reinicio del proceso

**Pedido:** al cargar si fue eficaz o no, se avisa al dueño. Si no es eficaz, el proceso arranca de nuevo. Si hay algunas eficaces, se decide si se abre un hallazgo nuevo.

**Hoy:** el dueño verifica cada acción; todas eficaces completa el hallazgo; **cualquier no eficaz lo cancela** (`_after_action_verified`). No avisa al dueño del resultado ni reinicia.

**Plan**
1. Definir qué es "arranca de nuevo": volver a `pending_analysis` (nuevo análisis, mismas acciones archivadas como historial) o crear un hallazgo vinculado. **Decidir con el cliente** antes de programar.
2. Caso mixto (algunas eficaces, otras no): el dueño decide con un asistente *Abrir hallazgo nuevo / Cerrar*; si abre, el nuevo hallazgo hereda origen, proceso y descripción, y enlaza al original.
3. Avisar al dueño con actividad y mail cada vez que se carga un resultado de eficacia.
4. Quitar el estado final `cancelled` por no eficaz o mantenerlo solo si el dueño elige cerrar.
5. Tests: todas eficaces; todas no eficaces (reinicio); mixto (con y sin hallazgo nuevo); aviso al dueño.

## 6. Acción de mejora

**Pedido (como se anotó):** muy parecida al análisis de causa, solo que el responsable decide si se confirma la ejecución o se rechaza, y esa decisión es válida.

**Hoy:** la mejora salta el análisis y el dueño agrega las acciones (`_planner` = dueño).

**A definir antes de implementar**
- ¿Quién es "el responsable" que confirma o rechaza: el responsable de cada acción o un responsable de la mejora?
- ¿"Se rechaza, la cual es válida" significa que un rechazo cierra la mejora sin penalizar?
- ¿La mejora conserva el paso de verificación de eficacia?

**Plan (provisorio):** reutilizar el flujo de acciones; el responsable usa los botones Finalizar/Rechazar que ya existen y un rechazo se considera una decisión válida (cierra la mejora como *rechazada*, sin marcarla como fallo). Ajustar textos y estado de cierre una vez respondidas las preguntas.

## 7. Liberación especial y acciones de la agenda

**Pedido:** que una acción de tu agenda te lleve a la liberación especial. Si alguno de los responsables rechaza, el flujo termina y se cancelan las acciones correctivas.

**Hoy:** las actividades apuntan al hallazgo o a la acción, no a la liberación. El rechazo de un área pasa la liberación a `rechazada`, pero **no cancela** los hallazgos vinculados.

**Plan**
1. En la agenda, que la actividad de una acción de liberación abra la liberación especial (`activity` del hallazgo vinculado con enlace, o ir de la acción a `special_release_id`). Agregar el botón *Ver liberación* en el hallazgo vinculado.
2. Al rechazar un área: pasar a `rechazada` (ya está) y cancelar los hallazgos y acciones vinculados pendientes, cerrando sus actividades y dejando una nota en el chatter con el motivo.
3. Tests: rechazo de un área cancela las acciones pendientes y deja el aviso; una acción ya finalizada no se toca.
4. Actualizar `docs/flujos.md`.

## Orden sugerido

1. Punto 4 (cambio chico, de permisos) y punto 7 (reglas de rechazo).
2. Punto 1 (modelos y migración), que es base de todo lo demás.
3. Punto 2 (mails) en cuanto haya servidor de correo.
4. Punto 5 y 6, después de responder las preguntas abiertas.
5. Punto 3, con su evaluación previa.
