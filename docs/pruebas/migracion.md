# Cargar el histórico de la app anterior

Trae a Odoo los hallazgos, acciones, liberaciones especiales, solicitudes de cambio y planificaciones de la app
original, con el estado que tenía cada cosa. No manda correos.

Qué carga y cómo decide cada caso está en el
[README de la migración](https://github.com/ffunes-cru/iso_sgc/blob/main/scripts/migracion/README.md).

## Antes de empezar

- Una cuenta de Google con permiso de lectura sobre el proyecto de Firebase de la app (rol *Cloud Datastore Viewer*).
- `gcloud` y `uv` en la máquina desde la que se exporta.
- El repositorio de la app original en esa máquina: de ahí salen el proyecto y la base.
- El módulo **ISO SGC** instalado en el servidor.
- Los usuarios de Odoo creados con el mismo mail que tenían en la app.

Los datos exportados tienen nombres, mails y los textos de los hallazgos. Van siempre a una carpeta fuera de
cualquier repositorio y no se mandan por correo ni por chat.

## Exportar de Firestore

1. Iniciar sesión con la cuenta de Google:

   ```bash
   gcloud auth application-default login
   ```

2. Desde la carpeta del repositorio de la app original, leer el proyecto y la base de su configuración:

   ```bash
   CONFIG="$(git show ec36e9a^:firebase-applet-config.json)"
   PROYECTO="$(jq -r .projectId <<< "$CONFIG")"
   BASE="$(jq -r .firestoreDatabaseId <<< "$CONFIG")"
   unset CONFIG
   ```

3. Bajar los datos. `--rehacer` vuelve a leer todo, para que no quede nada viejo de una bajada anterior:

   ```bash
   uv run --no-project --with google-cloud-firestore python \
       <carpeta de iso_sgc>/scripts/migracion/exportar_firestore.py datos \
       --proyecto "$PROYECTO" --base "$BASE" --salida ~/migracion-iso-datos --rehacer
   ```

4. Armar el resumen, que sí se puede compartir:

   ```bash
   python3 <carpeta de iso_sgc>/scripts/migracion/exportar_firestore.py esquema \
       --desde ~/migracion-iso-datos --salida ~/migracion-iso-esquema.txt
   ```

Cada documento leído cuenta para la cuota diaria de Firestore, que se comparte con la app. Bajar una sola vez.

## Llevar los datos al servidor

1. Copiar la carpeta al servidor, a la carpeta personal de quien corre la migración:

   ```bash
   rsync -a --chmod=D700,F600 ~/migracion-iso-datos/ <usuario>@<servidor>:migracion-iso-datos/
   ```

Si se exporta en el mismo servidor, este paso no hace falta.

## Simular

1. En el servidor, entrar a la carpeta `rrhh-local` del repositorio de infraestructura.
2. Correr la simulación. Hace todo, muestra el informe y deshace:

   ```bash
   ./importar_iso.sh ~/migracion-iso-datos
   ```

3. Leer el informe:

   | Parte | Qué mirar |
   |---|---|
   | **Resultado** | Los *creados* de cada colección, contra las cantidades del resumen del esquema. |
   | **Falta decidir** | Empresas, orígenes, tipos o procesos sin equivalencia. Mientras haya uno, no se puede cargar. |
   | **Avisos** | Lo que queda afuera y por qué, con el número de cada documento. |

4. Si hay algo en **Falta decidir**, crear `~/migracion-iso-datos/equivalencias.json` con la decisión de cada
   valor y volver a simular. El formato está en `equivalencias.ejemplo.json`, junto al importador.
5. Si faltan personas, abrir `~/migracion-iso-datos/personas-faltantes.txt`, crear esos usuarios en Odoo (o
   mapearlos en las equivalencias) y volver a simular.

Repetir hasta que el informe no tenga omitidos que no se esperen. El informe se puede compartir;
`personas-faltantes.txt`, no.

## Cargar

1. Avisar que Odoo se corta un minuto.
2. Cargar:

   ```bash
   ./importar_iso.sh ~/migracion-iso-datos aplicar
   ```

3. Confirmar con `s`. Al terminar dice **APLICADO** y reinicia Odoo.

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
| «falta addons/iso_sgc/scripts/migracion/importar_odoo.py» | El servidor tiene una versión del módulo anterior al importador. | Correr `./actualizar.sh`. |
| Un aviso «no se pudo cargar (…)» | Un documento con un dato que el importador no esperaba. | Abrir un issue con el aviso tal cual sale. No se cargó nada de ese documento. |
| Muchos omitidos por «no es usuario de Odoo» | Faltan usuarios, o tienen otro mail. | Crearlos, o mapearlos en `usuarios` de las equivalencias. |
| Se cargó y hay que empezar de nuevo | — | Solo borrando la base (`./reiniciar.sh`), que borra **todo**, también lo de RR. HH. |
