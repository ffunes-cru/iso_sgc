# Resolver conflictos de merge

Guía paso a paso, pensada para quien nunca resolvió uno. Si algo sale mal en cualquier momento,
`git merge --abort` vuelve todo al estado anterior sin perder nada.

## Por qué aparecen
Dos PRs tocaron el mismo lugar de un archivo. Pasa seguido acá porque **todos los PRs que agregan texto tocan los
mismos archivos generados**: `i18n/iso_sgc.pot`, `i18n/es_AR.po` y `docs/referencia.md`. Cuando se mergea uno, los
demás quedan en conflicto. Es normal y no significa que el código esté mal.

GitHub avisa en el PR: *This branch has conflicts that must be resolved*.

## Cómo se ve un conflicto
```
<<<<<<< issue-7-liberacion-rechazo      ← lo que agrega la rama del PR
| `special_release_id` | ...
=======
| `sheet_url` | ...                     ← lo que ya está en main
>>>>>>> origin/main
```
Hay que dejar el texto final correcto y **borrar las tres líneas** `<<<<<<<`, `=======` y `>>>>>>>`.
Casi siempre el texto final es *los dos lados juntos*.

## Paso a paso (en la terminal)
Ejemplo con la rama `issue-7-liberacion-rechazo`; cambiar el nombre por el de la rama del PR.

1. **Traer lo último y pararse en la rama del PR**
   ```bash
   git fetch origin
   git checkout issue-7-liberacion-rechazo
   ```
2. **Traer `main` adentro de la rama**
   ```bash
   git merge origin/main
   ```
   Git lista los archivos con `CONFLICTO`. `git status` los muestra como `UU`.
3. **Resolver cada archivo según su tipo** (tabla de abajo).
4. **Verificar que no quedó ningún marcador**
   ```bash
   grep -rn '^<<<<<<<\|^>>>>>>>' i18n docs models views
   ```
   No debe imprimir nada.
5. **Correr los tests** (tienen que dar `0 failed, 0 error(s)`)
   ```bash
   bash scripts/test-odoo.sh
   ```
6. **Cerrar el merge y subirlo**
   ```bash
   git add -A i18n docs models views
   git commit          # el mensaje de merge ya viene armado; sirve tal cual
   git push
   ```
   El PR deja de mostrar el conflicto.

## Qué hacer con cada archivo
| Archivo | Tipo | Cómo se resuelve |
|---|---|---|
| `i18n/iso_sgc.pot` | **Generado** | No se edita a mano. `git checkout --theirs i18n/iso_sgc.pot` (para sacar los marcadores) y `bash scripts/i18n.sh pot`. |
| `docs/referencia.md` | **Generado** | Igual: `git checkout --theirs docs/referencia.md` y `bash scripts/docs.sh`. El test compara el texto exacto, incluido el orden: por eso no se arregla a mano. |
| `i18n/es_AR.po` | A mano | Quedarse con **los dos lados**. Si queda enredado: `git checkout --theirs i18n/es_AR.po` y volver a agregar a mano las traducciones propias del PR (copiarlas de `git show HEAD:i18n/es_AR.po`). Cada `msgid` tiene que aparecer **una sola vez**. |
| `views/*.xml`, `models/*.py` | A mano | Casi siempre *los dos lados*. Revisar que el XML quede bien cerrado; el test `test_all_views_build` lo verifica. |
| `docs/flujos.md` y otros `.md` | A mano | Dejar los dos textos, en orden lógico. |

:::{important}
**No usar `scripts/i18n.sh update`** para arreglar el `.po`. Reformatea el archivo entero y el PR queda con cientos
de líneas de ruido. Las traducciones nuevas se agregan a mano al final del `.po`.
:::

## En la web de GitHub (solo para conflictos chicos)
En el PR, botón **Resolve conflicts**: por cada conflicto, *Accept current change* (la rama), *Accept incoming change*
(`main`) o *Accept both changes*; después *Mark as resolved* y *Commit merge*.
**No sirve para los archivos generados** (`.pot`, `referencia.md`), porque ahí no se puede regenerar ni correr los
tests. Para esos, usar la terminal.

## Cómo evitarlos
- Mergear los PRs de a uno y, antes del siguiente, traer `main` a su rama.
- No mezclar en un PR cambios que no tienen que ver: cuanto más chico, menos choca.
- Si el único conflicto es un archivo generado, la solución es siempre regenerarlo.

## Si el test de traducciones o de referencia falla después del merge
- `test_template_and_translation_match_the_code`: falta un texto en el `.pot` o en el `.po`. Regenerar el `.pot` y
  agregar la traducción a mano en `es_AR.po`.
- `test_referencia_actualizada`: correr `bash scripts/docs.sh` y commitear `docs/referencia.md`.
