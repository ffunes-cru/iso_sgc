# ISO SGC

Módulo de Odoo 19 para gestionar el **Sistema de Gestión de la Calidad (ISO 9001)**: hallazgos y acciones
correctivas, liberaciones especiales, solicitudes de cambio y la planificación anual de auditorías.

## Para quien usa el módulo

Hay una página por rol. Cada una es corta y también se imprime desde Odoo, en *ISO SGC → Guía de uso*.

| Quién | Página |
|---|---|
| Quien carga y sigue un hallazgo | [Dueño de un hallazgo](guia/dueno.md) |
| Quien analiza la causa y define las acciones | [Responsable del análisis](guia/analista.md) |
| Quien tiene una acción asignada | [Responsable de una acción](guia/responsable-accion.md) |
| Quien firma una liberación o revisa un cambio | [Revisor y aprobador](guia/revisor.md) |
| Quien administra el SGC en Odoo | [Administrador ISO](guia/administrador.md) |

Lo que vale para todos (la agenda, los avisos, los adjuntos) está en [Para todos](guia/index.md).
[Conceptos](conceptos.md) explica el negocio en palabras simples, con un glosario, y [Flujos](flujos.md) muestra
los estados de cada proceso y qué botón los cambia.

## Para quien lo instala y lo configura

- [Primeros pasos](primeros-pasos.md): de la instalación al primer hallazgo.
- [Instalar y actualizar el módulo](administracion/instalar.md) y [dar acceso a los usuarios](administracion/usuarios.md).
- [Mantener las listas](administracion/listas.md) y [cargar hallazgos desde una planilla](administracion/importar-hallazgos.md).
- [Configurar el correo](administracion/correo.md) y los [recordatorios de vencimiento](administracion/recordatorios.md).
- [Cargar el histórico de la app anterior](administracion/migracion.md), con su [archivo de equivalencias](administracion/migracion-equivalencias.md).
- [Problemas comunes](administracion/problemas.md).
- [Plan de pruebas](pruebas/index.md): lo que falta probar a mano, paso a paso.

## Para quien cambia el código

- [Arquitectura](arquitectura.md) y [conceptos de Odoo](odoo.md): cómo está armado y por qué.
- [Seguridad](seguridad.md): quién ve y hace qué.
- [Comandos, tests y traducciones](desarrollo.md) y [recetas](recetas.md): los cambios más habituales, paso a paso.
- [Referencia generada](referencia.md): modelos, campos, permisos y puntos de entrada, sacados del propio Odoo.
- [Código](codigo/index.md): una página por archivo Python, con el grafo de llamadas de cada función.
- [Sitio de documentación](sitio.md): cómo se genera y se publica este sitio.

## Estado

Lo que está hecho y lo que falta se sigue en un solo lugar: los
[issues del repositorio](https://github.com/ffunes-cru/iso_sgc/issues). Los pedidos que se validaron con el cliente
y cómo se resolvió cada uno están en [Pedidos validados](PENDIENTES.md).

```{toctree}
:hidden:
:caption: Para empezar

primeros-pasos
conceptos
flujos
```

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
:caption: Administración

administracion/instalar
administracion/usuarios
administracion/listas
administracion/importar-hallazgos
administracion/correo
administracion/recordatorios
administracion/migracion
administracion/migracion-exportar
administracion/migracion-equivalencias
administracion/problemas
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
seguridad
odoo
desarrollo
recetas
conflictos
sitio
referencia
PENDIENTES
codigo/index
```
