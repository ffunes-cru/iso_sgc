# Migración desde la app original (Firestore)

| Script | Qué hace |
|---|---|
| `exportar_firestore.py` | Baja los datos de la app a una carpeta privada y arma un resumen que se puede compartir. |
| `importar_odoo.py` | Carga esa carpeta en Odoo, dentro de `odoo shell`. Sin `MIGRACION_APLICAR=1` solo simula. |
| `equivalencias.ejemplo.json` | Plantilla del archivo de equivalencias. |

Cómo se usan está en la documentación:

- [Cargar el histórico de la app anterior](../../docs/administracion/migracion.md): los pasos.
- [Exportar los datos de la app](../../docs/administracion/migracion-exportar.md).
- [Archivo de equivalencias](../../docs/administracion/migracion-equivalencias.md).

Los datos exportados y el archivo de equivalencias no van a ningún repositorio.
