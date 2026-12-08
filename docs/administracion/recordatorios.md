# Recordatorios de vencimiento

Cada mañana el módulo le recuerda por correo a cada responsable lo que tiene con fecha límite cerca. Lo
controla un administrador de Odoo; lo enviado lo ve el administrador ISO.

## Qué se recuerda

| Qué | A quién | Mientras |
|---|---|---|
| El análisis de causas de un hallazgo | Al responsable del análisis | El hallazgo está pendiente de análisis |
| Una acción | A su responsable | La acción está pendiente y el hallazgo espera acciones |
| Una tarea de la planificación | A su responsable | La tarea no está finalizada |

Se avisa un mes antes de la fecha límite, tres días antes, el mismo día y, una vez vencida, cada semana.

- Cada aviso sale una sola vez.
- Si se cambia la fecha límite, los avisos empiezan de nuevo para la fecha nueva.
- A quien no tiene correo cargado no se le avisa. El aviso queda pendiente hasta que lo tenga.

## Ver a quién se le avisó

1. Entrar a **ISO SGC ‣ Configuración ‣ Recordatorios enviados**.
2. Buscar a la persona o el documento. Cada fila dice a quién se le avisó, sobre qué y cuándo.

Si alguien dice que no recibió un aviso, revisar ahí primero y después que la persona tenga el correo cargado
en su usuario.

## Cambiar la hora o apagar los recordatorios

1. Activar el modo desarrollador.
2. Entrar a **Ajustes ‣ Técnico ‣ Automatización ‣ Acciones planificadas**.
3. Abrir **ISO SGC: recordatorios de vencimiento por correo**.
4. Cambiar la hora de la próxima ejecución, o desactivar la acción.

:::{seealso}
- [Configurar el correo](correo.md): sin servidor de correo saliente los recordatorios quedan en la cola.
- [Probar los recordatorios de vencimiento](../pruebas/recordatorios.md).
:::
