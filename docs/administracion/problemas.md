# Problemas comunes

Qué revisar cuando un usuario avisa que algo no funciona.

| Síntoma | Causa | Qué hacer |
|---|---|---|
| «No tiene permiso para acceder a ISO …» | Falta el grupo **Usuario**. | [Dar acceso al usuario](usuarios.md). |
| No se ve una auditoría | Solo la ven los administradores, su responsable y las personas con quienes se compartió. | Compartirla desde la auditoría. |
| Un botón no aparece | Depende del estado y de quién mira. | Ver [Flujos](../flujos.md). |
| La actividad desapareció pero el ítem sigue pendiente | Alguien marcó la actividad como hecha a mano. | Completar el ítem con el botón del flujo. |
| No llegan los correos | No hay servidor de correo saliente, el usuario no tiene correo, o eligió recibir los avisos dentro de Odoo. | [Configurar el correo](correo.md). |
| No llegó un recordatorio | La fecha no cae en un aviso, o ya se había enviado. | Ver [Recordatorios de vencimiento](recordatorios.md). |

:::{seealso}
Los problemas al desarrollar (tests, traducciones, puerto ocupado) están en
[Comandos, tests y traducciones](../desarrollo.md#problemas-comunes).
:::
