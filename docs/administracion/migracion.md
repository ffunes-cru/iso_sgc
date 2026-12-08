# Cargar el histórico de la app anterior

Trae a Odoo los hallazgos, acciones, liberaciones especiales, solicitudes de cambio y planificaciones de la
aplicación original (React + Firebase), con el estado que tenía cada cosa. Lo hace quien administra el servidor,
una sola vez. Los scripts están en `scripts/migracion/`.

:::{important}
Los datos exportados tienen nombres, correos y los textos de los hallazgos. Van siempre a una carpeta fuera de
cualquier repositorio y no se mandan por correo ni por chat. El informe de la carga no tiene datos personales.
:::

## Antes de empezar

- El módulo instalado, con las **empresas** creadas en Odoo.
- Los **usuarios** creados en Odoo con el mismo correo que usaban en la app.
- Una credencial de solo lectura de Firestore. Ver [Exportar los datos de la app](migracion-exportar.md).
- Dejar de usar la app antes de exportar: lo que cambie después no se vuelve a traer.

## Pasos

1. **Exportar** los datos a una carpeta privada. Ver [Exportar los datos de la app](migracion-exportar.md).
2. **Simular** la carga. Corre dentro de `odoo shell`, en el servidor donde está la base:

   ```bash
   MIGRACION_DATOS=<carpeta de datos> MIGRACION_EQUIVALENCIAS=<equivalencias.json> \
       odoo shell -d <base> --no-http --log-level=warn < scripts/migracion/importar_odoo.py
   ```

   Hace todo, muestra un informe y deshace. No carga nada.
3. **Leer el informe.** Mientras tenga la sección «Falta decidir», no se puede cargar. Cada renglón se resuelve
   en el [archivo de equivalencias](migracion-equivalencias.md).
4. **Repetir** la simulación hasta que el informe no tenga nada por decidir y los omitidos sean los esperados.
5. **Cargar**: el mismo comando con `MIGRACION_APLICAR=1` adelante.
6. **Comprobar** el resultado con [la prueba de la carga](../pruebas/migracion.md).

Conviene hacer la primera carga sobre una copia de la base.

## Qué se carga

| De la app | En Odoo | Con qué estado |
|---|---|---|
| Hallazgos, con su análisis de causas | Hallazgos (`H-` correctivos, `M-` mejoras, con el número que tenían) | El que tenían, también cerrados, cancelados y rechazados |
| Acciones | Acciones del hallazgo | Pendiente, finalizada, cancelada o rechazada, con su informe y la verificación de eficacia |
| Liberaciones especiales | Liberaciones (`LE-`) con las cuatro firmas y la confirmación de Posventa | Borrador, pendiente, aprobada o rechazada; cada firma con su fecha y comentario |
| Solicitudes de cambio | Solicitudes (`SC-`) con la revisión de cada área, su cuestionario, la aprobación final y la comunicación | El que tenían |
| Planificaciones y tareas | Planificaciones, tareas e ítems de auditoría | No iniciada, en proceso o finalizada |

- Los vínculos se conservan: hallazgo con su liberación, con su solicitud y con el ítem de auditoría.
- Lo que quedó **abierto** aparece en **Mi agenda** de quien lo tiene que hacer. Lo cerrado no genera pendientes.
- No se manda ningún aviso.
- La numeración sigue después del número más alto cargado.
- Cada registro conserva su fecha de carga original.

No se migran los avisos y el historial de notificaciones de la app, ni los roles: los administradores ISO se
asignan a mano, como indica [Dar acceso a los usuarios](usuarios.md).

## Si se corre de nuevo

Cada registro cargado recuerda de qué documento de la app salió.

- Lo que ya está **no se toca**, aunque en la app haya cambiado: en Odoo pudo haber avanzado.
- Lo que antes quedó afuera, por ejemplo porque faltaba una persona, se carga.
- Las acciones nuevas de un hallazgo que ya estaba cargado no se agregan: van a mano.

## Si algo sale mal

| En el informe | Causa | Qué hacer |
|---|---|---|
| Todo omitido, con «empresa sin equivalencia» | Odoo no tiene una empresa con el nombre que usaba la app. | Completar `empresas` en las [equivalencias](migracion-equivalencias.md). |
| «documentos sin empresa» | Algunas solicitudes y planificaciones de la app no dicen empresa. | Completar `empresa_por_defecto`. |
| «es de un hallazgo que no se cargó» | La acción depende de un hallazgo omitido. | Resolver por qué se omitió el hallazgo; la acción entra sola. |
| «no es usuario de Odoo» | La persona no existe en Odoo o tiene otro correo. | Ver [Personas](migracion-equivalencias.md#personas). |
| Un origen, tipo o proceso en «Falta decidir» | En Odoo no hay una opción con exactamente ese nombre. | Completar `origenes`, `tipos` o `procesos`. |

:::{seealso}
**ISO SGC ‣ Configuración ‣ Importar hallazgos** es otra cosa: carga planillas y solo crea hallazgos abiertos.
Ver [Cargar hallazgos desde una planilla](importar-hallazgos.md).
:::
