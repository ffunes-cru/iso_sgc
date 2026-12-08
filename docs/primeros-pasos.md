# Primeros pasos

Lleva un Odoo 19 que ya existe hasta el primer hallazgo cargado. Lo hace quien administra el servidor, junto con
quien va a administrar el SGC. Cada paso enlaza a la página que lo explica entero.

## Antes de empezar

- Un Odoo 19 Community funcionando y acceso a su consola.
- Las empresas del grupo creadas en la misma base. Cada registro del módulo pertenece a una empresa.

## Pasos

1. **Instalar el módulo.** Agregar el repositorio al `addons_path` con el nombre `iso_sgc` e instalarlo:

   ```bash
   ./odoo-bin -d <base> -i iso_sgc --stop-after-init
   ```

   Ver [Instalar y actualizar el módulo](administracion/instalar.md).
2. **Dar acceso.** Cada persona necesita el grupo **Usuario** o **Administrador** de ISO SGC. Ver
   [Dar acceso a los usuarios](administracion/usuarios.md).
3. **Revisar las listas.** El origen, el tipo y el proceso de un hallazgo se eligen de listas que mantiene el
   administrador ISO. Ver [Mantener las listas](administracion/listas.md).
4. **Configurar el correo.** Sin servidor de correo saliente el módulo funciona, pero los avisos por correo no
   salen. Ver [Configurar el correo](administracion/correo.md).
5. **Traer lo anterior**, si hace falta:
   - desde una planilla: [Cargar hallazgos desde una planilla](administracion/importar-hallazgos.md);
   - desde la aplicación original: [Cargar el histórico de la app anterior](administracion/migracion.md).
6. **Cargar el primer hallazgo.** Entrar a **ISO SGC ‣ Hallazgos ‣ Hallazgos** y seguir
   [Dueño de un hallazgo](guia/dueno.md).

## Comprobar que quedó bien

- El menú **ISO SGC** aparece para un usuario con el grupo **Usuario**.
- Al guardar el hallazgo recibe su número y al responsable del análisis le aparece en **ISO SGC ‣ Mi agenda**.
- [Plan de pruebas](pruebas/index.md): lo que conviene probar a mano antes de usarlo en serio.

:::{seealso}
- [Conceptos](conceptos.md) y [Flujos](flujos.md), para entender qué hace cada proceso.
- [Problemas comunes](administracion/problemas.md).
:::
