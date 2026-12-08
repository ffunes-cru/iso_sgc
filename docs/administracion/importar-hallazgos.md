# Cargar hallazgos desde una planilla

Crea muchos hallazgos abiertos, con sus acciones, a partir de un archivo. Lo hace el administrador ISO.

## Antes de empezar

- Los usuarios de las personas que figuran en la planilla, ya creados en Odoo.
- Los orígenes, tipos y procesos que se van a usar, ya cargados en [las listas](listas.md).

## Preparar el archivo

1. Entrar a **ISO SGC ‣ Configuración ‣ Importar hallazgos**.
2. Hacer clic en **Descargar plantilla**. Trae las columnas, un ejemplo y una hoja *Listas* con los valores
   válidos de origen, tipo y proceso.
3. Completar una fila por acción. Las columnas del hallazgo se repiten en todas las filas del mismo hallazgo,
   que se reconoce por su *Referencia*.
4. Indicar cada persona por su mail o por su usuario de Odoo.
5. Guardar como `.xlsx` o `.csv`. Una planilla de Google Sheets se descarga como `.xlsx`.

## Verificar e importar

1. Subir el archivo.
2. Hacer clic en **Verificar**. Muestra fila por fila qué se crearía y qué está mal, sin crear nada.
3. Corregir el archivo y volver a subirlo, si hace falta.
4. Hacer clic en **Importar las correctas**.

## Qué queda cargado

- Los hallazgos sin errores, creados como si se hubieran cargado a mano: con su número, su análisis, sus
  acciones y las actividades de cada responsable.
- No se mandan mails.
- Las fechas límite ya vencidas se conservan.

Se puede volver a subir el archivo corregido: lo que ya se importó, con la misma *Referencia* y empresa, se
saltea.

:::{important}
Esta pantalla solo crea hallazgos abiertos. Para traer el histórico de la aplicación anterior con sus estados,
ver [Cargar el histórico de la app anterior](migracion.md).
:::
