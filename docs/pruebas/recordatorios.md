# Probar los recordatorios de vencimiento

Comprueba que la tarea programada le avise a cada responsable en la fecha que corresponde y una sola vez.

Los avisos salen un mes antes de la fecha límite, tres días antes, el mismo día y cada semana una vez vencida.
Para no esperar, se prepara un caso que cae justo hoy en uno de esos avisos y se corre la tarea a mano.

## Antes de empezar

- Activar el modo desarrollador.
- Un usuario de prueba con mail, que haga de responsable.
- Saber [ver los correos en la cola](correos.md).

## Preparar los casos

1. Crear un hallazgo correctivo con **Fecha límite del análisis** hoy.
2. En otro hallazgo que esté **Pendiente de acción**, crear una acción con fecha límite dentro de 3 días.
3. En **ISO SGC ‣ Planificación ‣ Planificaciones anuales**, abrir una planificación y hacer clic en **Agregar
   una tarea**, con fecha límite dentro de 30 días.
4. Crear otra acción con fecha límite dentro de 10 días. Esta no tiene que generar aviso.

## Correr la tarea

1. Entrar a **Ajustes ‣ Técnico ‣ Automatización ‣ Acciones planificadas**.
2. Abrir **ISO SGC: recordatorios de vencimiento por correo**.
3. Hacer clic en **Ejecutar de forma manual**.

## Comprobar

1. Entrar a **ISO SGC ‣ Configuración ‣ Recordatorios enviados**. Hay tres filas: el análisis, la acción de 3
   días y la tarea. La acción de 10 días no está.
2. En la cola de correos hay un correo por cada fila, con el asunto «Recordatorio: …» y cuánto falta.
3. Volver a hacer clic en **Ejecutar de forma manual**. No aparece ninguna fila ni correo nuevo.
4. Cambiar la fecha límite de la acción de 3 días a hoy y ejecutar otra vez. Aparece un aviso nuevo para esa
   acción: una fecha límite nueva empieza de cero.
5. Informar la acción como finalizada y ejecutar otra vez. No aparece nada: lo que ya no está pendiente no se
   recuerda.

## Al día siguiente

1. Revisar en **Acciones planificadas** que la tarea corrió sola a la mañana (columna de última ejecución).
2. Revisar que no haya repetido los avisos de ayer.

## Si algo sale mal

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| No aparece ninguna fila | Las fechas no caen en un aviso, o el responsable recibe por correo y no tiene la dirección cargada. | Revisar las fechas y el correo del usuario. |
| Aparece la fila pero no llega el correo | No hay servidor de correo saliente. | El correo queda en la cola; ver [Revisar los correos](correos.md). |
| La tarea no corre sola | Está apagada. | Activarla en **Acciones planificadas**. |
