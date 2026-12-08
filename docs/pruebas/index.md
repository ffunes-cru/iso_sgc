# Plan de pruebas

Lo que está programado y con tests automáticos, pero que todavía nadie probó a mano con datos y correo reales.
Cada página es una prueba: qué hace falta, los pasos y qué tiene que pasar.

Se hacen en el Odoo donde está instalado el módulo, entrando como **Administrador** de ISO SGC.

| Orden | Prueba | Qué falta comprobar | Estado |
|---|---|---|---|
| 1 | [Cargar el histórico de la app anterior](migracion.md) | Que los datos reales entren completos y con su estado. | Pendiente |
| 2 | [Recorrer un hallazgo de punta a punta](hallazgos.md) | La verificación de eficacia y sus tres salidas. | Pendiente |
| 3 | [Revisar los correos](correos.md) | Que cada aviso le llegue a quien corresponde, con el texto correcto. | Pendiente |
| 4 | [Probar los recordatorios de vencimiento](recordatorios.md) | Que la tarea programada avise una sola vez. | Pendiente |
| 5 | [Imprimir el avance de la planificación](pdf.md) | Que el PDF del avance salga bien y se pueda enviar. | Pendiente |

Conviene respetar el orden: con el histórico cargado, las demás pruebas se hacen sobre casos conocidos.

## Cómo anotar el resultado

- Si la prueba sale bien, cambiar **Pendiente** por la fecha en esta tabla.
- Si algo no coincide con lo que dice la página, abrir un issue en el repositorio con el número del documento
  (`H-0012`, `LE-0003`) y qué se esperaba. Sin nombres ni mails.
