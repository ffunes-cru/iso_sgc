# ISO SGC

Módulo de Odoo 19 para gestionar el **Sistema de Gestión de la Calidad (ISO 9001)**: hallazgos y acciones
correctivas, liberaciones especiales, solicitudes de cambio y la planificación anual de auditorías.

## Soy usuario: ¿qué tengo que hacer?

Entrá por tu rol. Cada página es corta y también se imprime desde Odoo, en *ISO SGC → Guía de uso*.

| Si sos… | Leé |
|---|---|
| Quien carga y sigue un hallazgo | [Dueño de un hallazgo](guia/dueno.md) |
| Quien analiza la causa y define las acciones | [Responsable del análisis](guia/analista.md) |
| Quien tiene una acción asignada | [Responsable de una acción](guia/responsable-accion.md) |
| Quien firma una liberación o revisa un cambio | [Revisor y aprobador](guia/revisor.md) |
| Quien administra el SGC en Odoo | [Administrador ISO](guia/administrador.md) |

Lo que vale para todos (la agenda, los avisos, los adjuntos) está en [Para todos](guia/index.md).

## Quiero entender cómo funciona

- [Conceptos](conceptos.md): el negocio en palabras simples y el glosario.
- [Flujos](flujos.md): los estados de cada proceso y qué botón los cambia.
- [Seguridad](seguridad.md): quién ve y hace qué.

## Administro o desarrollo el módulo

- [Operación](operacion.md): instalar, actualizar, correr los tests, traducciones y mails.
- [Recetas](recetas.md): los cambios más habituales, paso a paso.
- [Arquitectura](arquitectura.md) y [conceptos de Odoo](odoo.md): cómo está armado y por qué.
- [Referencia generada](referencia.md): modelos, campos, permisos y puntos de entrada, sacados del propio Odoo.

## Estado

Lo que está hecho y lo que falta se sigue en un solo lugar: los
[issues del repositorio](https://github.com/ffunes-cru/iso_sgc/issues). Los pedidos que se validaron con el cliente
y cómo se resolvió cada uno están en [Pedidos validados](PENDIENTES.md).

```{toctree}
:hidden:
:caption: Guía de uso

guia/index
guia/dueno
guia/analista
guia/responsable-accion
guia/revisor
guia/administrador
```

```{toctree}
:hidden:
:caption: Cómo funciona

conceptos
flujos
seguridad
```

```{toctree}
:hidden:
:caption: Operación

operacion
recetas
conflictos
```

```{toctree}
:hidden:
:caption: Pruebas

pruebas/index
pruebas/migracion
pruebas/hallazgos
pruebas/correos
pruebas/recordatorios
pruebas/pdf
```

```{toctree}
:hidden:
:caption: Desarrollo

arquitectura
odoo
referencia
PENDIENTES
codigo/index
```
