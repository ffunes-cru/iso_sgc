# Archivo de equivalencias de la migración

Es un archivo JSON con lo que el importador del histórico no puede decidir solo: a qué empresa, persona u opción
de Odoo corresponde cada valor de la app. Se pasa con `MIGRACION_EQUIVALENCIAS`, como indica
[Cargar el histórico de la app anterior](migracion.md). Hay una plantilla en
`scripts/migracion/equivalencias.ejemplo.json`.

El archivo no se guarda en el repositorio: la clave `usuarios` tiene correos.

## Ejemplo

```json
{
  "empresas": {
    "Planta Norte": "Empresa Ejemplo S.A.",
    "Planta Sur": "Otra Empresa S.R.L."
  },
  "empresa_por_defecto": "Planta Norte",
  "usuarios": {"persona@dominio-viejo.example": "persona@dominio-nuevo.example"},
  "usuarios_faltantes": "omitir",
  "origenes": {"Auditoria interna": "Auditoría interna"},
  "tipos": {},
  "procesos": {"Deposito": "Depósito"},
  "zona_horaria": "America/Argentina/Buenos_Aires"
}
```

## Claves

| Clave | Qué va | Si falta |
|---|---|---|
| `empresas` | Nombre de la empresa **en la app** → nombre exacto de la empresa **en Odoo**. | Se busca en Odoo una empresa con el mismo nombre que en la app. Si no hay, bloquea la carga. |
| `empresa_por_defecto` | Empresa de los documentos que no dicen cuál, con el nombre **de la app**. Pasa también por `empresas`. | Si hay documentos sin empresa, bloquea la carga. |
| `usuarios` | Correo en la app → login en Odoo, para quien tiene otro correo. | Cada persona se busca por login o por correo. |
| `usuarios_faltantes` | `"omitir"` o `"crear"`. Ver [Personas](#personas). | `"omitir"`. |
| `origenes`, `tipos`, `procesos` | Valor en la app → nombre de la opción en Odoo. Si la opción de destino no existe, se crea. | Solo se acepta un valor si en Odoo hay una opción con el mismo nombre. Si no, bloquea la carga. |
| `zona_horaria` | Zona con la que las fechas y horas de la app se pasan a día. | `America/Argentina/Buenos_Aires`. |

- Los nombres se comparan sin distinguir mayúsculas, pero los acentos y los espacios cuentan.
- Los nombres de las empresas en Odoo están en **Ajustes ‣ Usuarios y empresas ‣ Empresas**.
- **Origen, tipo y proceso se revisan caso por caso.** Los valores parecidos no se unifican solos: cada uno
  necesita su renglón, aunque apunten a la misma opción.

## Del informe al archivo

La sección «Falta decidir» del informe dice qué clave completar. El número entre paréntesis es la cantidad de
documentos afectados.

| Renglón del informe | Qué escribir |
|---|---|
| `empresas: «Planta Norte» (36)` | `"empresas": {"Planta Norte": "<empresa en Odoo>"}` |
| `empresa_por_defecto: «documentos sin empresa» (7)` | `"empresa_por_defecto": "<nombre en la app>"` |
| `origenes: «Auditoria interna» (12)` | `"origenes": {"Auditoria interna": "<opción en Odoo>"}` |
| `tipos: «…»`, `procesos: «…»` | Igual, en `tipos` o `procesos`. |

Mientras falten empresas, el importador no llega a mirar los demás datos. Los orígenes, tipos, procesos y
personas sin resolver aparecen recién en la simulación siguiente.

## Personas

Cada persona de la app se busca en Odoo por su correo. Si no está:

- Con `"usuarios_faltantes": "omitir"`, lo que la necesita sí o sí **queda afuera** y se cuenta en el informe: el
  hallazgo de ese dueño, la acción de ese responsable, la tarea, la liberación o la solicitud que creó. Donde la
  persona es opcional (responsable del análisis, firmante, revisor), el campo queda vacío.
- Con `"usuarios_faltantes": "crear"`, se crea el usuario con el nombre y el correo de la app, en el grupo
  **Usuario** de ISO SGC, sin mandarle invitación.

El informe solo dice cuántas personas faltan. Cuáles son queda en `personas-faltantes.txt`, dentro de la carpeta
de datos: tiene correos y no se comparte. Lo usual es simular, crear o mapear a quienes faltan y volver a simular.

## El informe

| Sección | Qué dice |
|---|---|
| Resultado | Por cada tipo de documento: creados, ya estaban y omitidos. Usuarios creados y personas que faltan. |
| Falta decidir | Lo que bloquea la carga hasta resolverlo en este archivo. |
| Avisos | Por qué se omitió cada documento, con su número (`H-0012`, `LE-0003`). |

No tiene nombres, correos ni textos, así que se puede compartir.
