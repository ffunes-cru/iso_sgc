# Sitio de documentación

Toda la documentación está en `docs/` y se lee en <https://ffunes-cru.github.io/iso_sgc/>. El sitio se genera
con [Sphinx](https://www.sphinx-doc.org/), la herramienta con la que Odoo arma su propia documentación, y junta:

- estos documentos, con sus diagramas;
- la **referencia del código**: una página por archivo Python de `models/` y `tools/`. De cada función muestra
  la firma, el docstring, el código y un **grafo de llamadas**.

El sitio no se guarda en git. Para generarlo no hace falta Odoo, porque lee el código sin importarlo.

## Generarlo en la máquina

```bash
# Una vez: instalar Graphviz, que dibuja los grafos (Arch: pacman -S graphviz; Debian/Ubuntu: apt install graphviz)
./scripts/docs.sh sitio     # lo arma en docs/_build/html; abrir docs/_build/html/index.html
./scripts/docs.sh servir    # lo muestra en http://127.0.0.1:8000 y se actualiza al guardar
```

El script usa `uv`. Sin `uv`: `pip install -r docs/requirements.txt` en un entorno virtual aparte y después
`sphinx-build -W --keep-going docs docs/_build/html`.

| Archivo | Qué hace |
|---|---|
| `docs/conf.py` | Configuración del sitio. |
| `docs/index.md` | Portada y menú. Un documento nuevo de `docs/` se agrega a mano en el `toctree` que corresponda: una página fuera del menú hace fallar la generación. |
| `docs/_ext/odoo_codigo.py` | Extensión propia: arma las páginas de código y los grafos. Un archivo Python nuevo aparece solo. |
| `docs/requirements.txt` | Paquetes que hacen falta para generarlo. |

La opción `-W` hace fallar la generación ante cualquier advertencia, por ejemplo un enlace roto entre documentos
o a un archivo del módulo. Los enlaces del `README.md`, que queda fuera del sitio, los revisa
`scripts/check_links.py`.

## Publicación

- El **CI** arma el sitio en cada push (job `docs` de `.github/workflows/ci.yml`) y lo deja como artefacto
  `documentacion`, descargable desde la corrida. Un enlace roto aparece ahí, antes del merge.
- Cada push a `main` que toca `docs/`, `models/` o `tools/` publica el sitio en GitHub Pages
  (`.github/workflows/docs.yml`). También se puede lanzar a mano desde la pestaña *Actions*. Tarda un par de
  minutos.

## Cómo se escribe cada tipo de página

- **Guía de uso** (`docs/guia/`): una página por rol. Odoo imprime estas mismas páginas en PDF, y
  [tools/guide.py](../tools/guide.py) solo entiende títulos, párrafos, listas, negrita, cursiva y código. No
  usar tablas, notas ni enlaces ahí. Los menús se escriben en cursiva con flechas (*ISO SGC → Mi agenda*) y los
  botones en negrita: [tests/test_guide.py](../tests/test_guide.py) comprueba que existan.
- **Administración** (`docs/administracion/`) y **pruebas** (`docs/pruebas/`): una tarea por página, con pasos
  numerados. Menús en negrita con ‣, botones, campos y estados en negrita, tal cual se ven en pantalla. Sin
  nombres técnicos.
- **Desarrollo**: explica el diseño y enlaza al archivo (`[models/iso_finding.py](../models/iso_finding.py)`)
  en vez de copiar código. En GitHub el enlace abre el archivo y en el sitio lleva a su página de código.
- `docs/referencia.md` es generado: no se edita a mano.

## Grafos de llamadas

El grafo de una función muestra a la izquierda quién la llama y a la derecha a quién llama, hasta dos niveles.
Cada caja lleva a esa función.

| En el grafo | Qué es |
|---|---|
| Caja violeta | La función que se está viendo. |
| Caja gris | Otra función del módulo. |
| Nota amarilla | Algo de Odoo que la llama sin que figure en el código Python: un botón de una vista, un cron, una acción de servidor, un campo calculado o un decorador del ORM (`depends`, `constrains`, `onchange`). |
| Línea punteada | Una llamada supuesta por el nombre del método, cuando no se sabe de qué modelo es el objeto. |

No aparecen las llamadas al propio Odoo (`write`, `search`), ni `super()`, ni las que se arman en tiempo de
ejecución.
