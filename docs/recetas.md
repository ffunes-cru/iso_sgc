# Recetas

Cambios habituales, paso a paso. Al terminar cualquiera: correr los tests, regenerar la
[referencia](referencia.md) (`./scripts/docs.sh`), actualizar traducciones si cambió un texto, y commitear todo junto.

## Cambios que no requieren programar (como administrador ISO)

- **Orígenes, tipos y procesos de hallazgo** (los desplegables del hallazgo): Configuración → Orígenes de hallazgo,
  Tipos de hallazgo y Procesos de hallazgo. Una opción sin empresa se ofrece en todas; con empresa, solo en esa.
  Para dejar de ofrecer una opción se **archiva**: los hallazgos que la usan la conservan. Las que usa el propio
  sistema (por ejemplo *Auditoría Interna* u *Otros*) se pueden renombrar o archivar, pero no eliminar.
- **Cláusulas de auditoría:** Configuración → Cláusulas de auditoría. Cada cláusula se escribe una sola vez; si se
  corrige, cambia en todos los procesos que la usan.
- **Procesos de auditoría** (objetivo, entregables y qué cláusulas le aplican, elegidas de esa lista):
  ISO SGC → Configuración → Procesos de auditoría.
- **Actividades rutinarias que se ofrecen al crear la planificación:** Configuración → Actividades rutinarias.
- **Áreas y preguntas de las solicitudes de cambio:** Configuración → Áreas de solicitudes de cambio.
  Las solicitudes ya creadas **conservan su copia** de las preguntas; el cambio vale para las nuevas.
- **Alcance de auditoría por empresa:** Ajustes → Empresas → pestaña *ISO SGC*.

## Cargar hallazgos desde una planilla (como administrador ISO)

*Configuración → Importar hallazgos.*

1. **Descargar plantilla**: trae las columnas, un ejemplo y una hoja *Listas* con los valores válidos de origen, tipo
   y proceso.
2. Completar **una fila por acción**; las columnas del hallazgo se repiten en las filas del mismo hallazgo, que se
   reconoce por su *Referencia*. Las personas van por su mail o usuario de Odoo. Sirve `.xlsx` o `.csv`
   (una planilla de Google Sheets se descarga como `.xlsx`).
3. **Verificar**: muestra fila por fila qué se crearía y qué está mal, sin crear nada.
4. **Importar las correctas**: crea los hallazgos sin errores por el flujo normal (numeración, análisis, acciones y
   actividades). No manda mails. Las fechas límite ya vencidas se conservan.

Se puede volver a subir el archivo corregido: lo que ya se importó (misma *Referencia* y empresa) se saltea.

## Agregar un campo a un hallazgo (o a otro modelo)

1. Declararlo en el modelo (`models/iso_finding.py`) con `string="..."` en inglés y `help="..."`: todo campo lleva su ayuda
   (`tests/test_field_help.py` falla si falta) y su traducción.
2. Mostrarlo en la vista (`views/iso_finding_views.xml`); si debe ser de solo lectura en ciertos estados, usar `readonly="state != '...'"`.
3. Si es un campo de **estado** (no se debe editar a mano), agregarlo al conjunto `PROTECTED_FIELDS` del modelo.
4. Actualizar el módulo, traducir el texto nuevo, regenerar la referencia.
5. Agregar el test que ejerza la regla (ver `tests/test_finding_workflow.py`).

## Agregar una acción (botón) al flujo

1. Escribir el método `action_xxx` en el modelo: **primero** validar quién (`AccessError`) y en qué estado (`UserError`), **después** escribir con `self._transition({...})`.
2. Agregar el botón en la vista con `invisible=` para que solo lo vea quien corresponde. La validación real es la del método.
3. Si el cambio avisa a alguien, programar una actividad (`activity_schedule`) o publicar un mensaje (`message_post`); recordar `Markup` si lleva HTML y escapar siempre el texto del usuario.
4. Test con `with_user` para al menos: quien puede, quien no puede, y estado equivocado.
5. Actualizar el diagrama y la tabla de [flujos](flujos.md) y, si lo ve el usuario, la [guía de uso](guia/index.md).
6. Sumar la transición y la regla a los tests de propiedades (`tests/test_propiedades.py`).

## Agregar un estado a un proceso

1. Agregarlo a la `Selection` del campo `state`.
2. Si es columna del tablero, incluirlo (o no) en `_expand_states`.
3. Revisar los `invisible`/`readonly` de las vistas y los filtros de búsqueda.
4. Actualizar el diagrama en [flujos](flujos.md) y los tests de transición.

## Agregar un área a las solicitudes de cambio

Alcanza con crearla en Configuración → Áreas de solicitudes de cambio y cargar sus preguntas: las **nuevas** solicitudes ya la incluyen.
(Si las áreas deben figurar en una vista fija, agregar el `code` en los tests de `test_change_request.py`.)

## Agregar una frecuencia a las actividades rutinarias

1. Agregar el valor a `FREQUENCIES` (`models/iso_calendar.py`).
2. Definir sus fechas en `tools/calendar_rules.py::frequency_instances` y su test en `tests/test_calendar_rules.py`.

## Cambiar un permiso

1. Modelo y grupo → `security/ir.model.access.csv`; filas → `security/iso_rules.xml`.
2. Si la regla de registro es más amplia que el permiso real de un campo, **agregar la validación en el modelo** (`write` o el método de acción).
3. Test con `with_user` que pruebe el caso permitido y el prohibido; ver `tests/test_security.py` y `tests/test_review_findings.py`.
4. Actualizar [seguridad](seguridad.md).

## Resolver un conflicto de merge

Ver [Resolver conflictos](conflictos.md): paso a paso, y qué archivos generados se regeneran en vez de editarse.
