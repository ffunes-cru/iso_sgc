# Exportar los datos de la app

Baja los datos de la aplicación original desde Firestore a una carpeta privada. Es el primer paso de
[Cargar el histórico de la app anterior](migracion.md).

`scripts/migracion/exportar_firestore.py` tiene dos órdenes:

| Orden | Qué saca | Se puede compartir |
|---|---|---|
| `esquema` | Resumen: colecciones, campos, tipos, valores de catálogo y controles en cantidades | Sí |
| `datos` | Cada colección completa en un JSON | **No**: tiene nombres, mails y textos de los hallazgos |

Firestore no tiene un esquema propio y `gcloud firestore export` saca todo junto a un bucket (y pide
facturación activa), así que el esquema se arma leyendo los documentos.

## Acceso

Hace falta una credencial de solo lectura del proyecto de Firebase, con el rol *Cloud Datastore Viewer*:

- `gcloud auth application-default login`, con una cuenta que tenga acceso al proyecto, o
- una clave de cuenta de servicio, con `GOOGLE_APPLICATION_CREDENTIALS` apuntando al archivo. La clave no
  va al repositorio y se borra al terminar la migración.

El proyecto y la base están en `firebase-applet-config.json` de la app (`projectId` y
`firestoreDatabaseId`). La base de la app no es la `(default)`.

## Uso

```sh
# 1. Datos, a una carpeta fuera de cualquier repositorio (queda con permisos solo para el usuario).
uv run --no-project --with google-cloud-firestore python scripts/migracion/exportar_firestore.py datos \
    --proyecto <projectId> --base <firestoreDatabaseId> --salida ~/migracion-iso-datos

# 2. Esquema, desde la carpeta ya bajada: no vuelve a leer de Firestore.
python3 scripts/migracion/exportar_firestore.py esquema --desde ~/migracion-iso-datos --salida ~/migracion-iso-esquema.txt
```

`esquema --proyecto … --base …` también lee directo de Firestore sin guardar datos en disco, pero gasta
las mismas lecturas que `datos`.

## Qué baja `datos`

- Colecciones: `users`, `findings`, `special_releases`, `change_requests`, `iso_calendars`, `config`.
- Subcolecciones, cada una en su archivo: `analysis` y `correctiveActions` (de los hallazgos) y `tasks`
  (de las planificaciones). Cada documento trae `_path`, de donde sale a qué hallazgo o planificación
  pertenece.
- Con `--todas`, también avisos, historial y pruebas de conexión, que no se migran.
- **Nunca** guarda `googleSheetsToken` ni `googleSheetsTokenTime` de los usuarios: son credenciales.
- No vuelve a leer las colecciones que ya están en la carpeta (`--rehacer` las lee de nuevo).

Cada documento leído cuenta para la cuota diaria de Firestore (50.000 en el plan gratuito, **compartida
con la app**). Por eso conviene bajar `datos` una vez y sacar el esquema con `--desde`.

## Qué muestra el esquema y qué no

- De cada campo, también los anidados (`approvals.calidad.status`, `reviews.<área>.checklist[].applies`; las
  ocho áreas de una solicitud de cambio se resumen juntas):
  en cuántos documentos está y con qué tipo.
- **Valores**, solo de los campos de catálogo: empresa, origen, tipo, proceso, estado, categoría, rol,
  frecuencia, misión y las respuestas de los cuestionarios. Si un campo tiene más de 80 valores
  distintos, alguno largo o con `@`, se informa solo la cantidad.
- **Formato**, no valor, de los números de hallazgo, liberación y solicitud, y de las fechas.
- Cantidad por **año** de las fechas.
- **Controles** en cantidades: correctivos sin tipo o proceso, números repetidos, acciones o análisis
  huérfanos, responsables que no están entre los usuarios.
- Nunca: nombres, mails, descripciones, comentarios ni identificadores de documento.

Conviene leer el resumen antes de compartirlo: origen, tipo y proceso eran texto libre en la app y
pueden traer algo que no corresponde.
