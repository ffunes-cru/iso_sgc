# Revisar los correos

Comprueba que cada aviso salga una sola vez, a la persona correcta y con el texto correcto.

No hace falta un servidor de correo para revisar el contenido: sin él, Odoo deja cada correo en la cola y ahí
se puede leer. Para probar que **llegan**, sí hace falta.

## Antes de empezar

- Activar el modo desarrollador: sin él no se ve el menú **Técnico**.
- Usuarios de prueba con un mail cargado. A quien no tiene mail no se le escribe.
- Para probar la entrega: un servidor en **Ajustes ‣ Técnico ‣ Correo electrónico ‣ Servidores de correo
  saliente**, y usuarios de prueba con casillas que se puedan leer.

## Ver los correos que generó una acción

1. Hacer la acción de la tabla de abajo.
2. Entrar a **Ajustes ‣ Técnico ‣ Correo electrónico ‣ Correos electrónicos**.
3. Abrir el correo más nuevo y revisar destinatario, asunto y cuerpo. El enlace del cuerpo lleva al registro.

## Qué probar

| Acción | Correo que tiene que aparecer |
|---|---|
| Cargar un hallazgo | Uno al dueño, de confirmación. Otro al responsable del análisis, si es otra persona. |
| Cambiar el responsable del análisis | Uno al nuevo responsable. Ninguno al anterior. |
| Crear una acción | Uno a su responsable. |
| Cambiar el responsable de una acción | Uno al nuevo responsable. |
| Terminar de verificar la eficacia como administrador | Uno al dueño. |
| Verificar todas las acciones como **No eficaz** | Uno al responsable del análisis: el hallazgo arranca de nuevo. |
| Enviar una solicitud de cambio a revisión | Uno a cada revisor de área. |

## Qué no tiene que aparecer

- Ningún correo a quien se asignó algo a sí mismo.
- Ningún correo repetido al guardar de nuevo sin cambiar al responsable.
- Ningún aviso genérico de Odoo («Se le asignó…») por estas mismas tareas.
- Ningún correo por los hallazgos que crean solas las liberaciones especiales y las solicitudes de cambio.

## Idioma

1. Cambiar el idioma de un usuario de prueba a inglés en sus preferencias.
2. Asignarle una acción.
3. El correo sale en inglés. A los demás les sigue saliendo en español.

## Recibir los avisos dentro de Odoo

1. Entrar como un usuario de prueba y abrir **Mis preferencias ‣ Notificación**.
2. Elegir **En Odoo** y guardar.
3. Con otro usuario, asignarle una acción.
4. El aviso aparece en la bandeja de entrada de **Conversaciones** del usuario de prueba, y en la cola no hay
   ningún correo para esa persona.
5. Volver a **Por correos**: el aviso siguiente sale otra vez por correo.
