# Recorrer un hallazgo de punta a punta

Comprueba el circuito completo de un hallazgo correctivo y las tres salidas de la verificación de eficacia.

## Antes de empezar

- Tres usuarios de prueba distintos: uno hace de **dueño**, otro de **responsable del análisis** y otro de
  **responsable de la acción**. Con una sola persona en los tres papeles no se ve quién puede hacer qué.
- Entrar con cada uno en una ventana privada distinta, para no cerrar sesión cada vez.

## Del hallazgo a la verificación

1. Como dueño, crear un hallazgo correctivo en **ISO SGC ‣ Hallazgos** y asignar el responsable del análisis.
   Queda **Pendiente de análisis**.
2. Como analista, completar el análisis de causas y hacer clic en **Guardar análisis**. Pasa a **Pendiente de
   acción**.
3. Como analista, agregar dos acciones con su responsable y fecha límite.
4. Como responsable, abrir **ISO SGC ‣ Mis acciones**, escribir el informe de cada una y hacer clic en
   **Finalizar**. Al informar la última, el hallazgo pasa a **Pendiente de verificación**.
5. Como dueño, abrir el hallazgo y marcar cada acción como **Eficaz** o **No eficaz**.

## Las tres salidas

Repetir el recorrido tres veces, cambiando el paso 5:

| En el paso 5 | Qué tiene que pasar |
|---|---|
| Las dos **Eficaz** | El hallazgo queda **Completado**. |
| Las dos **No eficaz** | Vuelve a **Pendiente de análisis** y **Ronda** pasa a 2. Las acciones anteriores quedan como historial. |
| Una y una | Queda **Pendiente de decisión**. El dueño elige **Abrir hallazgo vinculado** o **Cerrar sin hallazgo nuevo**. |

En la tercera salida, probar los dos botones (hace falta un hallazgo para cada uno):

- **Abrir hallazgo vinculado**: el original queda **Completado** y aparece uno nuevo que lo continúa.
- **Cerrar sin hallazgo nuevo**: el original queda **Cancelado**.

## Qué más mirar

- En cada paso, **Mi agenda** de quien tiene que actuar muestra el pendiente, y desaparece al hacerlo.
- Quien no es el responsable no ve el botón: el dueño no puede guardar el análisis, y el analista no puede
  verificar la eficacia.
