# Instalar y actualizar el módulo

Deja el módulo funcionando en un Odoo 19 que ya existe. Lo hace quien administra el servidor.

## Antes de empezar

- Acceso a la consola del servidor de Odoo.
- Las empresas del grupo creadas en la misma base: los registros de cada una quedan separados solos.

## Instalar

1. Agregar el repositorio al `addons_path` de Odoo, con el nombre `iso_sgc`.
2. Instalar el módulo:

   ```bash
   ./odoo-bin -d <base> -i iso_sgc --stop-after-init
   ```

3. [Dar acceso a los usuarios](usuarios.md).
4. [Configurar el correo](correo.md).

## Actualizar

1. Traer la versión nueva del repositorio.
2. Actualizar el módulo:

   ```bash
   ./odoo-bin -d <base> -u iso_sgc --stop-after-init
   ```

3. Reiniciar Odoo.

## Al actualizar desde una versión anterior a la 19.0.1.1.0

Desde esa versión, el origen, el tipo y el proceso de un hallazgo son listas y no texto libre. La actualización
convierte cada texto que ya estaba cargado en una opción, tal cual estaba escrito.

1. Actualizar el módulo como siempre.
2. Leer el registro de Odoo: lista las opciones creadas a partir de textos que no estaban en las listas.
3. Revisar esas opciones como indica [Mantener las listas](listas.md). La columna **Hallazgos** dice cuántos usan
   cada una.

:::{seealso}
[Cargar el histórico de la app anterior](migracion.md), si hay que traer los datos de la aplicación original.
:::
