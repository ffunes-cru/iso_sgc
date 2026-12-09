# Imprimir el avance de la planificación

Comprueba el informe de avance, el único documento que el módulo arma en PDF. En la máquina de desarrollo no se
pudo ver, porque no tiene el programa que lo genera; el servidor sí.

## Imprimir y enviar

1. Entrar a **ISO SGC ‣ Planificación ‣ Planificaciones anuales** y abrir una planificación con tareas en
   distintos estados.
2. Hacer clic en **Imprimir avance**.
3. Revisar el PDF:
   - Las cantidades de tareas, finalizadas y vencidas coinciden con las de la pantalla.
   - Cada tarea aparece con su responsable, fecha límite y estado.
   - Los acentos se ven bien y ninguna tabla queda cortada entre páginas.
4. Hacer clic en **Enviar avance por mail**. Se abre la ventana de redacción con el PDF ya adjunto.
5. Elegir un destinatario de prueba y enviar. Revisar en la [cola de correos](correos.md) que el correo lleva
   el PDF.

## Si algo sale mal

| Síntoma | Causa probable | Qué hacer |
|---|---|---|
| El PDF sale sin estilos o en blanco | Odoo no puede leer sus propios archivos al armarlo. | Revisar el parámetro `web.base.url` (o `report.url`) en **Ajustes ‣ Técnico**. |
| Error al imprimir | Falta el programa `wkhtmltopdf` en el servidor. | Usar la imagen oficial de Odoo, que lo trae. |
