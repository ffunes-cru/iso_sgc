# Cargar el histórico de la app anterior

Trae a Odoo los hallazgos, acciones, liberaciones especiales, solicitudes de cambio y planificaciones de la
aplicación original, con el estado que tenía cada cosa. Lo hace quien administra el servidor, una sola vez.

## Cómo es la carga

1. Un script exporta los datos de Firestore a una carpeta privada, fuera de cualquier repositorio.
2. Otro script importa esa carpeta en Odoo. No manda correos.

La importación tiene una simulación previa, que muestra un informe y deshace todo, y se puede repetir las veces
que haga falta antes de cargar.

## Dónde están los pasos

- [Cargar el histórico de la app anterior](../pruebas/migracion.md), en el plan de pruebas: el paso a paso para
  exportar, simular, cargar y comprobar.
- [README de la migración](https://github.com/ffunes-cru/iso_sgc/blob/main/scripts/migracion/README.md): qué
  carga cada script, las equivalencias y qué pasa con las personas que no son usuarios de Odoo.

:::{important}
No confundir con **ISO SGC ‣ Configuración ‣ Importar hallazgos**, que carga planillas y solo crea hallazgos
abiertos. Ver [Cargar hallazgos desde una planilla](importar-hallazgos.md).
:::
