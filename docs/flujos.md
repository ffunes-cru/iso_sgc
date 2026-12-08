# Flujos

Cada flujo avanza **solo** con los botones indicados. Entre paréntesis, quién puede usarlos.

## Hallazgo y acciones

```mermaid
stateDiagram-v2
    [*] --> pendiente_analisis: crear (correctivo)
    [*] --> pendiente_accion: crear (mejora, sin análisis)
    pendiente_analisis --> pendiente_accion: Guardar análisis<br/>(responsable del análisis, admin)
    pendiente_accion --> pendiente_verificacion: todas las acciones terminadas
    pendiente_accion --> rechazado: alguna acción rechazada (todas terminadas)
    pendiente_accion --> cancelado: todas canceladas
    pendiente_verificacion --> completado: todas verificadas eficaces
    pendiente_verificacion --> pendiente_analisis: ninguna eficaz<br/>(ronda nueva)
    pendiente_verificacion --> pendiente_decision: algunas eficaces y otras no
    pendiente_decision --> completado: Abrir hallazgo vinculado<br/>(dueño, admin)
    pendiente_decision --> cancelado: Cerrar sin hallazgo nuevo<br/>(dueño, admin)
```

| Quién | Qué | Condición |
|---|---|---|
| Responsable del análisis | Escribir y guardar el análisis de causa | Hallazgo *pendiente de análisis*; el dueño solo lo asigna y no puede hacerlo |
| Responsable del análisis (correctivo) o dueño (mejora) | Agregar acciones | Hallazgo *pendiente de acción*; fecha límite no pasada |
| Responsable de la acción | **Finalizar / Cancelar / Rechazar** con informe | Acción pendiente; el comentario es obligatorio |
| Dueño | **Eficaz / No eficaz** por acción finalizada | Una vez por acción |
| Dueño | **Abrir hallazgo vinculado / Cerrar sin hallazgo nuevo** | Hallazgo *pendiente de decisión* |

Al verificar la última acción finalizada:

- **Todas eficaces:** el hallazgo queda *completado*.
- **Ninguna eficaz:** arranca de nuevo, sin límite de veces (una mejora vuelve a *pendiente de acción*, porque no
  tiene análisis). Sube la **ronda**, el análisis se escribe otra vez (el
  anterior queda en el historial de mensajes) y las acciones de la ronda anterior quedan como historial: se ven
  en gris y ya no cuentan para cerrar.
- **Algunas eficaces y otras no:** queda *pendiente de decisión* y el dueño elige. Si abre un **hallazgo vinculado**,
  el nuevo hereda empresa, categoría, origen, tipo, proceso y descripción, este queda *completado* (las eficaces
  se dan por cumplidas) y cada uno enlaza al otro. Si **cierra sin hallazgo nuevo**, queda *cancelado*.

En los tres casos el resultado queda en el historial y, si lo cargó otra persona, se le avisa al dueño por mail.

Una acción *cancelada* no necesita verificación y no impide cerrar. Si **todas** se cancelan, el hallazgo queda *cancelado*.

## Liberación especial

```mermaid
stateDiagram-v2
    [*] --> borrador
    borrador --> pendiente_aprobacion: Enviar a aprobación<br/>(creador, admin)
    pendiente_aprobacion --> aprobada: 4 áreas firmaron Y Posventa confirmó
    pendiente_aprobacion --> rechazada: alguna área rechazó
```

- Cada área activa debe tener aprobador; **Comercial no puede excluirse**. Posventa es obligatorio.
- La firma la da solo el aprobador asignado (o un admin); **rechazar exige comentario**.
- Un administrador puede corregir una firma una vez enviada.
- En borrador, el creador puede agregar acciones: cada una crea un hallazgo ya *pendiente de acción*.
- **Si la liberación se rechaza** el flujo termina: se cancelan las acciones pendientes de sus hallazgos vinculados (se cierran sus tareas y queda una nota). Las acciones ya finalizadas no se tocan.
- Desde el hallazgo o la acción vinculados, el botón *Ver liberación especial* lleva a la liberación (también desde la agenda).
- Borrar una LE (solo admin) borra también sus hallazgos vinculados.

## Solicitud de cambio

```mermaid
stateDiagram-v2
    [*] --> borrador
    borrador --> revision_sectorial: Enviar a revisión<br/>(creador, admin)
    revision_sectorial --> aprobacion_final: todas las áreas aplicables aprobaron
    revision_sectorial --> rechazada: alguna área rechazó
    aprobacion_final --> aprobada: aprobador final aprueba
    aprobacion_final --> rechazada: aprobador final rechaza
```

1. **Borrador:** el creador completa la propuesta, marca las áreas que aplican, elige revisor de cada una y fija la fecha límite (general, y opcionalmente una propia por área). Al menos un área tiene que aplicar.
2. **Revisión:** cada revisor responde *Aplica* (Sí o No; empieza sin responder, así no se aprueba sin leer) y, si es Sí, *Requiere acción*. Cada acción requerida se crea desde su fila.
   Solo el revisor asignado decide (ni siquiera un admin; un admin puede *reasignar* al revisor).
   **Aprobar** exige todo respondido y todas las acciones creadas; **rechazar** no exige nada.
3. **Aprobación final:** el creador (o un admin) designa al aprobador y la fecha; solo ese aprobador decide.
4. **Comunicación:** al decidir, se avisa a creador, aprobador y revisores y queda registrado.

## Planificación anual y auditorías

```mermaid
stateDiagram-v2
    [*] --> no_iniciada
    no_iniciada --> en_proceso: Iniciar
    en_proceso --> finalizada: Finalizar
    no_iniciada --> finalizada: Finalizar
    finalizada --> en_proceso: Reabrir<br/>(en una auditoría, solo admin)
```

- **Cómo se crea:** *Planificación → Planificaciones anuales → Crear planificación anual* (o el menú del mismo
  nombre). No hay botón *Nuevo*: una planificación siempre se genera con el asistente.
- **Cómo se ve:** abrir la planificación y usar **Ver calendario**; **Agregar una tarea** suma una auditoría o
  actividad que no se generó (solo admin).
- **Informe de avances** (solo admin): en la planificación, *Imprimir avance* genera el PDF (totales, grilla de
  auditorías por proceso y trimestre, actividades rutinarias) y *Enviar avance por mail* abre el redactor con el
  PDF adjunto para elegir a quién va.
- En el asistente, las auditorías internas van en una grilla: una fila por proceso y una columna por trimestre.
- El asistente (solo admin) genera las tareas: auditorías trimestrales (15 mar/jun/sep/dic) y actividades por frecuencia
  (anual 30 nov; semestral 30 jun y 15 dic; trimestral fin de trimestre; mensual el 28).
- **Finalizar** exige comentario; en una auditoría, además *personal auditado* y que la conclusión no conserve los `[textos entre corchetes]` de la plantilla.
- Una **auditoría finalizada** queda bloqueada para su responsable.
- **Desde una auditoría:** una *oportunidad* genera un hallazgo de mejora (con su acción); una *no conformidad* menor/mayor genera un hallazgo correctivo pendiente de análisis. Cada ítem se vincula una sola vez.
- **Compartir** una auditoría da acceso de lectura a los usuarios elegidos y avisa; los correos externos reciben el aviso pero no acceso.
- Las auditorías solo las ven el administrador, su responsable y a quienes se les compartió.
