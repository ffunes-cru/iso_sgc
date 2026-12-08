# Dueño de un hallazgo

El dueño es quien detecta o recibe el hallazgo y lo sigue hasta el cierre. No hace el análisis de causa: lo asigna.

## Cargar un hallazgo

1. Entrar a *ISO SGC → Hallazgos → Hallazgos* y hacer clic en **Nuevo**.
2. Elegir la **categoría**: *Correctiva* si es un desvío que necesita análisis de causa, *Mejora* si es una oportunidad.
3. Completar fecha, **origen** y descripción. En un correctivo también son obligatorios el **tipo** y el **proceso**. Las tres listas las mantiene el administrador ISO; si falta una opción, pedírsela.
4. En un correctivo, elegir el **responsable del análisis** y su fecha límite.
5. Guardar. El hallazgo recibe su número (H- para correctivos, M- para mejoras) y al dueño le llega un aviso que confirma la carga. Al responsable del análisis le llega el suyo.

## Mientras se trabaja

- Un correctivo queda *Pendiente de análisis* hasta que el responsable guarda el análisis; después pasa a *Pendiente de acción*.
- En una **mejora** no hay análisis: las acciones las agrega el dueño, en la misma ficha, con responsable y fecha límite.
- El dueño puede cambiar al responsable del análisis mientras esté pendiente; el aviso le llega solo al nuevo.

## Verificar la eficacia

Cuando todas las acciones están informadas, el hallazgo pasa a *Pendiente de verificación* y aparece en la agenda del dueño.

1. Abrir cada acción finalizada desde la ficha del hallazgo.
2. Hacer clic en **Eficaz** o **No eficaz**. Se hace una sola vez por acción.

Según el resultado:

- **Todas eficaces:** el hallazgo queda *Completado*.
- **Ninguna eficaz:** el hallazgo arranca de nuevo. Vuelve a *Pendiente de análisis* (una mejora, a *Pendiente de acción*), sube la **ronda** y las acciones anteriores quedan en gris, como historial. No hay límite de rondas.
- **Algunas sí y otras no:** queda *Pendiente de decisión* y el dueño tiene que elegir:
- **Abrir hallazgo vinculado:** se crea un hallazgo nuevo por lo que no fue eficaz, con los mismos datos, y este queda *Completado*. Los dos quedan enlazados.
- **Cerrar sin hallazgo nuevo:** el hallazgo queda *Cancelado*.

## Si una acción se rechaza o se cancela

- Si el responsable **rechaza** una acción, cuando no quedan acciones pendientes el hallazgo queda *Rechazado*.
- Una acción **cancelada** no necesita verificación. Si se cancelan todas, el hallazgo queda *Cancelado*.
