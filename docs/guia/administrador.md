# Administrador ISO

Mantenés las listas, armás la planificación anual y sacás los informes. También podés actuar en lugar de otra persona cuando hace falta destrabar algo.

## Listas de los hallazgos

En *ISO SGC → Configuración* están *Orígenes de hallazgo*, *Tipos de hallazgo* y *Procesos de hallazgo*.

- Una opción **sin empresa** se ofrece en todas las empresas; con empresa, solo en esa.
- Para dejar de ofrecer una opción, **archivala**: los hallazgos que la usan la conservan.
- La columna *Hallazgos* dice cuántos usan cada opción.

## Cargar hallazgos desde una planilla

1. Entrá a *ISO SGC → Configuración → Importar hallazgos* y tocá **Descargar plantilla**.
2. Completá una fila por acción. Las filas con la misma *Referencia* son un mismo hallazgo.
3. Subí el archivo y tocá **Verificar**: muestra fila por fila qué se crearía y qué está mal, sin crear nada.
4. Tocá **Importar las correctas**. Lo que ya se importó no se duplica si volvés a subir el archivo.

## Planificación anual

1. Entrá a *ISO SGC → Planificación → Planificaciones anuales* y tocá **Crear planificación anual**.
2. Elegí el año. En la pestaña **Auditorías internas** hay una fila por proceso y una columna por trimestre: elegí el auditor de la fila y cambiá un trimestre si lo audita otra persona.
3. En **Actividades rutinarias** indicá la frecuencia y el responsable de cada una.
4. Tocá **Crear planificación**. Cada responsable recibe el detalle de sus tareas.

Después, desde la ficha de la planificación:

- **Ver calendario** muestra sus tareas en el calendario.
- **Agregar una tarea** suma una auditoría o actividad que no se generó.
- **Imprimir avance** genera el informe en PDF y **Enviar avance por mail** lo manda adjunto a quien elijas.

Los procesos que se auditan, sus cláusulas y entregables se mantienen en *ISO SGC → Configuración → Procesos de auditoría* y *ISO SGC → Configuración → Cláusulas de auditoría*.

## Solicitudes de cambio

Las áreas que revisan y sus preguntas están en *ISO SGC → Configuración → Áreas de solicitudes de cambio*. Las solicitudes ya creadas conservan su copia de las preguntas.

## Cuando algo se traba

- Podés **reasignar** al revisor de una revisión abierta o al responsable de una tarea.
- Podés corregir una firma de una liberación ya enviada con **Marcar aprobada (admin)**, **Marcar rechazada (admin)** o **Restablecer (admin)**.
- Una auditoría finalizada queda bloqueada para su responsable: solo vos podés **Reabrir**la.
- Los informes están en *ISO SGC → Reportes → Análisis de hallazgos* y *ISO SGC → Reportes → Análisis de acciones*.

## Recordatorios de vencimiento

Cada mañana el sistema le recuerda al responsable de cada acción, análisis de causas y tarea de la planificación que tiene una fecha límite cerca: un mes antes, tres días antes, el mismo día y, si se venció, una vez por semana. El recordatorio llega por correo, o a la bandeja de Odoo de quien lo eligió así en sus preferencias.

En *ISO SGC → Configuración → Recordatorios enviados* se ve a quién se le avisó, sobre qué y cuándo. Si alguien dice que no recibió un aviso, revisá ahí primero, y después cómo recibe las notificaciones esa persona (*Mis preferencias → Notificación*) y que tenga el correo cargado en su usuario.
