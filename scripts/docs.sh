#!/usr/bin/env bash
# Documentation of the module.
#   scripts/docs.sh          -> regenerates docs/referencia.md from Odoo's own metadata (throw-away DB).
#                               Commit it: the tests fail when it is stale.
#   scripts/docs.sh sitio    -> builds the MkDocs site in site/ (strict: a broken link fails)
#   scripts/docs.sh servir   -> serves the site on http://127.0.0.1:8000, reloading on save
# The site needs no Odoo: mkdocs runs with uvx (or with an installed mkdocs-material).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
mkdocs() { if command -v uvx >/dev/null; then uvx --with mkdocs-material mkdocs "$@"; else command mkdocs "$@"; fi; }
case "${1:-}" in
  sitio) cd "$HERE" && mkdocs build --strict && echo "Sitio: $HERE/site/index.html"; exit ;;
  servir) cd "$HERE" && mkdocs serve; exit ;;
esac
LINK="$(mktemp -d)"   # expose the repo as `iso_sgc`, first in the addons path (see test-odoo.sh)
ln -s "$HERE" "$LINK/iso_sgc"
ODOO_DIR="${ODOO_DIR:-$HOME/odoo_sv/odoo}"
DB="iso_sgc_docs_$$"; DATA="$(mktemp -d)"
cleanup() { dropdb --force --if-exists "$DB" 2>/dev/null || true; rm -rf "$DATA" "$LINK"; }
trap cleanup EXIT
PORT="$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')"
cd "$ODOO_DIR"
.venv/bin/python odoo-bin -d "$DB" --addons-path="$LINK,$ODOO_DIR/addons,$ODOO_DIR/odoo/addons" --data-dir="$DATA" \
  --http-port="$PORT" --log-level=warn -i iso_sgc --stop-after-init --without-demo >/dev/null
echo "from odoo.addons.iso_sgc.tools.documentacion import escribir; print(escribir(env))" | \
  .venv/bin/python odoo-bin shell -d "$DB" --addons-path="$LINK,$ODOO_DIR/addons,$ODOO_DIR/odoo/addons" \
  --data-dir="$DATA" --http-port="$PORT" --log-level=warn 2>/dev/null | tail -1
