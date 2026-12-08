# Cargar el histórico de la app anterior

Comprueba que los hallazgos, acciones, liberaciones especiales, solicitudes de cambio y planificaciones de la app
original quedaron en Odoo completos y con el estado que tenía cada cosa.

## Antes de empezar

- El histórico ya está cargado con los scripts de migración. Qué carga cada uno y cómo se usan está en el
  [README de la migración](https://github.com/ffunes-cru/iso_sgc/blob/main/scripts/migracion/README.md).
- Tener a mano el informe de la carga, con la cantidad de registros *creados* de cada tipo.

:::{important}
Los datos exportados tienen nombres, correos y los textos de los hallazgos. Van siempre a una carpeta fuera de
cualquier repositorio y no se mandan por correo ni por chat.
:::

## Comprobar

1. Entrar a **ISO SGC ‣ Hallazgos** y quitar los filtros. La cantidad coincide con los *creados*.
2. Abrir un hallazgo que en la app estaba completado. Tiene que estar **Completado**, con su análisis de causas
   y sus acciones finalizadas y verificadas.
3. Abrir un hallazgo que estaba pendiente de acción. Sus acciones pendientes conservan la fecha límite original,
   aunque ya haya pasado.
4. Abrir una liberación especial aprobada en **ISO SGC ‣ Liberaciones especiales**. Las firmas tienen quién,
   cuándo y el comentario.
5. Abrir una solicitud de cambio aprobada en **ISO SGC ‣ Solicitudes de cambio**. Cada área tiene su
   cuestionario respondido.
6. Abrir una auditoría finalizada en **ISO SGC ‣ Planificación ‣ Planificaciones anuales**. Sus ítems llevan al
   hallazgo que generaron.
7. Entrar como una persona con pendientes y abrir **ISO SGC ‣ Mi agenda**. Aparece lo que tenía abierto y nada
   de lo cerrado.
8. Crear un hallazgo de prueba. Su número sigue después del más alto cargado. Borrarlo.

## Si algo sale mal

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| Faltan registros respecto del informe | Un documento con un dato que el importador no esperaba. | Buscar el aviso en el informe y abrir un issue con el texto tal cual sale. |
| Muchos omitidos por «no es usuario de Odoo» | Faltan usuarios, o tienen otro correo. | Crearlos, o indicarlos en las equivalencias, y volver a cargar. |
