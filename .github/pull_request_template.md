<!-- Qué cambia y por qué. Si resuelve un issue: "Closes #N". -->

## Antes de pedir la revisión

- [ ] `./scripts/test-odoo.sh` pasa.
- [ ] **¿Cambió el comportamiento?** Actualicé `docs/flujos.md` y, si lo ve el usuario, la guía de `docs/guia/` o el tutorial de `docs/administracion/`.
- [ ] **¿Cambió un modelo, un campo, un permiso o un botón?** Regeneré `docs/referencia.md` (`./scripts/docs.sh`).
- [ ] **¿Hay textos nuevos?** Están en `i18n/iso_sgc.pot` y traducidos en `i18n/es_AR.po`. Los campos nuevos tienen `help`.
- [ ] **¿Agregué una página de documentación?** Está en un `toctree` de `docs/index.md` y enlazada desde donde corresponde.
- [ ] El README sigue siendo corto: lo nuevo va a `docs/`, y el estado, a los issues.
