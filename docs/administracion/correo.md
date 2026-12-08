# Configurar el correo

Los avisos por correo salen solo si Odoo tiene un servidor de correo saliente. Lo configura un administrador de
Odoo.

Las actividades de **Mi agenda** y del reloj de Odoo funcionan sin correo.

## Antes de empezar

- Los datos del servidor de correo de la empresa.
- El modo desarrollador activado: sin él no se ve el menú **Técnico**.

## Cargar el servidor de correo saliente

1. Entrar a **Ajustes ‣ Técnico ‣ Correo electrónico ‣ Servidores de correo saliente**.
2. Crear el servidor y probar la conexión.
3. Comprobar que cada usuario tenga su correo cargado.

Sin servidor, Odoo deja los correos en la cola y quedan sin enviar.

## Qué avisos manda el módulo

| Cuándo | A quién |
|---|---|
| Se carga un hallazgo | Al dueño, como confirmación, también si lo cargó otra persona |
| Se asigna o se cambia el responsable del análisis | Al nuevo responsable |
| Se crea una acción o se cambia su responsable | Al nuevo responsable |
| Se termina de verificar la eficacia de las acciones | Al dueño, si la cargó otra persona |
| El hallazgo arranca de nuevo porque ninguna acción fue eficaz | Al responsable del análisis |
| Una solicitud de cambio se envía a revisión | A cada revisor de área |
| Se reasigna un revisor | Al nuevo revisor |

- Cada aviso sale una sola vez y en el idioma de quien lo recibe.
- Usan las notificaciones estándar de Odoo: cada persona elige cómo recibirlos en
  **Mis preferencias ‣ Notificación**. **Por correos** es el valor por defecto; con **En Odoo** llegan a la
  bandeja de entrada de Odoo y no se manda correo.
- No se avisa a quien se asignó algo a sí mismo.
- No se avisa al dueño de los hallazgos que crean solas las liberaciones especiales y las solicitudes de cambio.
- Reemplazan a los avisos genéricos de Odoo («Se le asignó…»), que para estas tareas ya no se envían.

## Cambiar el texto de un correo

1. Entrar a **Ajustes ‣ Técnico ‣ Correo electrónico ‣ Plantillas de correo electrónico**.
2. Buscar las plantillas del módulo y abrir la que se quiere cambiar.
3. Corregir el asunto o el cuerpo y guardar.

:::{seealso}
- [Recordatorios de vencimiento](recordatorios.md): los avisos que salen solos cada mañana.
- [Revisar los correos](../pruebas/correos.md): cómo comprobar cada aviso.
:::
