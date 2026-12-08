# Recetas

Los cambios de código más habituales, paso a paso. Al terminar cualquiera: correr los tests, regenerar la
[referencia](referencia.md) (`./scripts/docs.sh`), actualizar las traducciones si cambió un texto, y commitear
todo junto. Los comandos están en [Comandos, tests y traducciones](desarrollo.md).

Lo que se cambia sin programar (listas, áreas, preguntas, plantillas de correo) está en
[Mantener las listas](administracion/listas.md) y en [Configurar el correo](administracion/correo.md).

## Agregar un campo a un hallazgo (o a otro modelo)

1. Declararlo en el modelo ([models/iso_finding.py](../models/iso_finding.py)) con la etiqueta en inglés y su
   ayuda: todo campo lleva su ayuda ([tests/test_field_help.py](../tests/test_field_help.py) falla si falta) y su
   traducción.
2. Mostrarlo en la vista ([views/iso_finding_views.xml](../views/iso_finding_views.xml)). Si debe ser de solo
   lectura en ciertos estados, usar `readonly` con una expresión sobre el estado, como los campos vecinos.
3. Si es un campo de **estado**, que no se debe editar a mano, agregarlo al conjunto `PROTECTED_FIELDS` del modelo.
4. Actualizar el módulo, traducir el texto nuevo y regenerar la referencia.
5. Agregar el test que ejerza la regla, como los de
   [tests/test_finding_workflow.py](../tests/test_finding_workflow.py).

## Agregar una acción (botón) al flujo

1. Escribir el método `action_xxx` en el modelo. **Primero** valida quién (`AccessError`) y en qué estado
   (`UserError`); **después** escribe con `_transition`, del mixin
   [models/iso_abstract_workflow.py](../models/iso_abstract_workflow.py).
2. Agregar el botón en la vista con `invisible` para que solo lo vea quien corresponde. La validación real es la
   del método.
3. Si el cambio avisa a alguien, programar una actividad (`activity_schedule`) o publicar un mensaje
   (`message_post`). Usar `Markup` si lleva HTML y escapar siempre el texto del usuario.
4. Test con `with_user` para al menos: quien puede, quien no puede y el estado equivocado.
5. Actualizar el diagrama y la tabla de [flujos](flujos.md) y, si lo ve el usuario, la
   [guía de uso](guia/index.md).
6. Sumar la transición y la regla a los tests de propiedades
   ([tests/test_propiedades.py](../tests/test_propiedades.py)).

## Agregar un estado a un proceso

1. Agregarlo a las opciones (`Selection`) del campo `state`.
2. Si es columna del tablero, incluirlo (o no) en `_expand_states`.
3. Revisar los `invisible` y `readonly` de las vistas y los filtros de búsqueda.
4. Actualizar el diagrama en [flujos](flujos.md) y los tests de transición.

## Agregar un área a las solicitudes de cambio

No hace falta programar: se crea desde la configuración, como indica
[Mantener las listas](administracion/listas.md), y las solicitudes **nuevas** ya la incluyen. Si las áreas deben
figurar en una vista fija, agregar su código (`code`) en
[tests/test_change_request.py](../tests/test_change_request.py).

## Agregar una frecuencia a las actividades rutinarias

1. Agregar el valor a `FREQUENCIES`, en [models/iso_calendar.py](../models/iso_calendar.py).
2. Definir sus fechas en `frequency_instances`, de [tools/calendar_rules.py](../tools/calendar_rules.py), y su
   test en [tests/test_calendar_rules.py](../tests/test_calendar_rules.py).

## Cambiar un permiso

1. El permiso de un grupo sobre un modelo va en
   [security/ir.model.access.csv](../security/ir.model.access.csv); el filtro de registros, en
   [security/iso_rules.xml](../security/iso_rules.xml).
2. Si la regla de registro es más amplia que el permiso real de un campo, **agregar la validación en el modelo**,
   en `write` o en el método de la acción.
3. Test con `with_user` que pruebe el caso permitido y el prohibido, como los de
   [tests/test_security.py](../tests/test_security.py) y
   [tests/test_review_findings.py](../tests/test_review_findings.py).
4. Actualizar [seguridad](seguridad.md).

## Resolver un conflicto de merge

Ver [Resolver conflictos de merge](conflictos.md): paso a paso, y qué archivos generados se regeneran en vez de
editarse.
