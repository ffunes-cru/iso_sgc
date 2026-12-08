# ISO SGC

Módulo de Odoo 19 (Community) para gestionar el **Sistema de Gestión de la Calidad (ISO 9001)**: hallazgos y
acciones correctivas, liberaciones especiales, solicitudes de cambio y la planificación anual de auditorías.
Reemplaza a la aplicación anterior (React + Firebase).

| Proceso | Qué resuelve |
|---|---|
| **Hallazgos y acciones** | Registrar un desvío o una mejora, analizar la causa, asignar acciones, verificar su eficacia y cerrar. |
| **Liberaciones especiales** | Autorizar un desvío de materia prima o producto terminado con la firma de cuatro áreas y la confirmación de Posventa. |
| **Solicitudes de cambio** | Evaluar un cambio con el cuestionario de cada área, generar las acciones que surjan y cerrar con una aprobación final. |
| **Planificación anual** | Generar las auditorías internas y las actividades rutinarias del año, ejecutarlas y levantar hallazgos desde las auditorías. |
| **Mi agenda** | Una sola lista con todo lo que espera a cada persona, con su fecha límite. |

## Documentación

Toda la documentación está en [`docs/`](docs/index.md) y se publica como un sitio en
<https://ffunes-cru.github.io/iso_sgc/>.

| Para | Empezar por |
|---|---|
| Usar el módulo | [Guía de uso por rol](docs/guia/index.md) (también se imprime desde Odoo: *ISO SGC → Guía de uso*), [conceptos](docs/conceptos.md) y [flujos](docs/flujos.md) |
| Instalarlo y configurarlo | [Instalar y actualizar](docs/administracion/instalar.md), [usuarios](docs/administracion/usuarios.md), [listas](docs/administracion/listas.md) y [correo](docs/administracion/correo.md) |
| Cambiar el código | [Arquitectura](docs/arquitectura.md), [seguridad](docs/seguridad.md), [recetas](docs/recetas.md) y la [referencia generada](docs/referencia.md) |

Para ver el sitio en la máquina mientras se escribe: `./scripts/docs.sh servir`
([cómo se genera](docs/sitio.md)).

## Instalación

Agregar el repositorio al `addons_path` con el nombre `iso_sgc` e instalar:

```bash
./odoo-bin -d <base> -i iso_sgc --stop-after-init
```

Después, dar a cada usuario el grupo **ISO SGC / Usuario** o **Administrador**. Actualizar y configurar el
correo: ver [Instalar y actualizar](docs/administracion/instalar.md). Correr los tests: ver
[Comandos, tests y traducciones](docs/desarrollo.md).

## Estado

Lo que falta y lo que se está haciendo se sigue en un solo lugar: los
[issues](https://github.com/ffunes-cru/iso_sgc/issues). Lo ya resuelto queda en los issues cerrados y en sus
pull requests.

## Licencia

AGPL-3.0. Ver [`LICENSE`](LICENSE).
