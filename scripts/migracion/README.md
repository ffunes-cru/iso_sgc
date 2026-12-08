# Migración desde la app original (Firestore)

Son dos pasos, cada uno con su script:

1. `exportar_firestore.py` baja los datos de la app a una carpeta privada (y arma un resumen que sí se puede compartir).
2. `importar_odoo.py` carga esa carpeta en Odoo, con los estados que tenía cada cosa. Ver [Importar en Odoo](#importar-en-odoo).

## Exportar

`exportar_firestore.py` tiene dos órdenes:

| Orden | Qué saca | Se puede compartir |
|---|---|---|
| `esquema` | Resumen: colecciones, campos, tipos, valores de catálogo y controles en cantidades | Sí |
| `datos` | Cada colección completa en un JSON | **No**: tiene nombres, mails y textos de los hallazgos |

Firestore no tiene un esquema propio y `gcloud firestore export` saca todo junto a un bucket (y pide
facturación activa), así que el esquema se arma leyendo los documentos.

## Acceso

Hace falta una credencial de sólo lectura del proyecto de Firebase, con el rol *Cloud Datastore Viewer*:

- `gcloud auth application-default login`, con una cuenta que tenga acceso al proyecto, o
- una clave de cuenta de servicio, con `GOOGLE_APPLICATION_CREDENTIALS` apuntando al archivo. La clave no
  va al repositorio y se borra al terminar la migración.

El proyecto y la base están en `firebase-applet-config.json` de la app (`projectId` y
`firestoreDatabaseId`). La base de la app no es la `(default)`.

## Uso

```sh
# 1. Datos, a una carpeta fuera de cualquier repositorio (queda con permisos sólo para el usuario).
uv run --no-project --with google-cloud-firestore python exportar_firestore.py datos \
    --proyecto <projectId> --base <firestoreDatabaseId> --salida ~/migracion-iso-datos

# 2. Esquema, desde la carpeta ya bajada: no vuelve a leer de Firestore.
python3 exportar_firestore.py esquema --desde ~/migracion-iso-datos --salida ~/migracion-iso-esquema.txt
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
- **Valores**, sólo de los campos de catálogo: empresa, origen, tipo, proceso, estado, categoría, rol,
  frecuencia, misión y las respuestas de los cuestionarios. Si un campo tiene más de 80 valores
  distintos, alguno largo o con `@`, se informa sólo la cantidad.
- **Formato**, no valor, de los números de hallazgo, liberación y solicitud, y de las fechas.
- Cantidad por **año** de las fechas.
- **Controles** en cantidades: correctivos sin tipo o proceso, números repetidos, acciones o análisis
  huérfanos, responsables que no están entre los usuarios.
- Nunca: nombres, mails, descripciones, comentarios ni identificadores de documento.

Conviene leer el resumen antes de compartirlo: origen, tipo y proceso eran texto libre en la app y
pueden traer algo que no corresponde.

## Importar en Odoo

`importar_odoo.py` corre dentro de `odoo shell`, en el servidor donde está la base:

```sh
# Simulación: hace todo, muestra el informe y deshace. Se corre las veces que haga falta.
MIGRACION_DATOS=~/migracion-iso-datos MIGRACION_EQUIVALENCIAS=~/migracion-iso-equivalencias.json \
    odoo shell -d <base> --no-http --log-level=warn < importar_odoo.py

# Cuando el informe está bien, lo mismo con MIGRACION_APLICAR=1 adelante.
```

Conviene probarlo primero sobre una copia de la base.

### Qué carga

| De la app | En Odoo | Con qué estado |
|---|---|---|
| Hallazgos, con su análisis de causas | Hallazgos (`H-` correctivos, `M-` mejoras, con el número que tenían) | El que tenían, también cerrados, cancelados y rechazados |
| Acciones | Acciones del hallazgo | Pendiente, finalizada, cancelada o rechazada, con su informe y la verificación de eficacia |
| Liberaciones especiales | Liberaciones (`LE-`) con las cuatro firmas y la confirmación de Posventa | Borrador, pendiente, aprobada o rechazada; cada firma con su fecha y comentario |
| Solicitudes de cambio | Solicitudes (`SC-`) con la revisión de cada área, su cuestionario respondido, la aprobación final y la comunicación | El que tenían |
| Planificaciones y tareas | Planificaciones, tareas e ítems de auditoría (oportunidades y no conformidades) | No iniciada, en proceso o finalizada |

- Los vínculos se conservan: hallazgo ↔ liberación, hallazgo ↔ solicitud y pregunta del cuestionario, ítem de auditoría ↔ hallazgo.
- Lo que quedó **abierto** aparece en *Mi agenda* de quien lo tiene que hacer. Lo cerrado no genera pendientes.
- **No se manda ningún correo.**
- La numeración sigue después del número más alto cargado.
- Cada registro conserva su fecha de carga original.

No se migran: avisos e historial de notificaciones de la app, ni los roles (los administradores ISO se asignan a
mano en Odoo).

### Equivalencias

Un JSON con lo que el script no puede decidir solo (hay un ejemplo en `equivalencias.ejemplo.json`). Todo es
opcional: sin archivo, se usa el mismo nombre.

| Clave | Para qué |
|---|---|
| `empresas` | Nombre de la empresa en la app → nombre en Odoo, cuando no coinciden. |
| `empresa_por_defecto` | Empresa (nombre en la app) de las solicitudes y planificaciones que no dicen cuál. |
| `usuarios` | Mail en la app → login en Odoo, para quien tiene otro mail. Sin esto se busca por login o mail. |
| `usuarios_faltantes` | `"omitir"` (por defecto) o `"crear"`. Ver abajo. |
| `origenes`, `tipos`, `procesos` | Valor en la app → nombre de la opción en Odoo. Si el nombre de destino no existe, se crea. |
| `zona_horaria` | Para pasar las fechas a día. Por defecto, la de Argentina. |

**Origen, tipo y proceso se revisan caso por caso.** Un valor de la app sólo se toma solo si en Odoo hay una
opción con exactamente el mismo nombre. Los parecidos no se unifican: el informe los lista en «Falta decidir» y
**no se puede aplicar** hasta que cada uno tenga su equivalencia. Lo mismo con una empresa desconocida.

### Personas

Cada persona se busca en Odoo por su mail. Si no está:

- Con `"usuarios_faltantes": "omitir"`, lo que la necesita sí o sí (el hallazgo de ese dueño, la acción de ese
  responsable, la tarea, la liberación o solicitud que creó) **queda afuera** y se cuenta en el informe. Donde la
  persona es opcional (responsable del análisis, firmante, revisor), el campo queda vacío.
- Con `"usuarios_faltantes": "crear"`, se crea el usuario con el nombre y mail de la app, en el grupo *Usuario*
  de ISO SGC, sin mandarle invitación.

El informe sólo dice cuántas personas faltan. Cuáles son queda en `personas-faltantes.txt`, dentro de la carpeta
de datos: tiene mails, no se comparte. Lo usual es simular, crear o mapear a quienes faltan y volver a simular.

### Repetible

Cada registro cargado recuerda de qué documento de la app salió. Al correr de nuevo:

- Lo que ya está **no se toca**, aunque en la app haya cambiado: en Odoo pudo haber avanzado.
- Lo que antes quedó afuera (por ejemplo, porque faltaba una persona) se carga.
- Las acciones nuevas de un hallazgo que ya estaba cargado no se agregan: van a mano.

Por eso el corte conviene hacerlo de una vez: se deja de usar la app, se exporta y se importa.

### El informe

Tiene cantidades por colección (creados, ya estaban, omitidos), lo que falta decidir y los avisos, con el número
del documento (`H-0012`, `LE-0003`). No tiene nombres, mails ni textos, así que se puede compartir.
