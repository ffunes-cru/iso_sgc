#!/usr/bin/env bash
# Documentation of the module.
#   scripts/docs.sh          -> regenerates docs/referencia.md from Odoo's own metadata (throw-away DB).
#                               Commit it: the tests fail when it is stale.
#   scripts/docs.sh sitio    -> builds the Sphinx site in docs/_build/html (-W: a warning, e.g. a broken link, fails)
#   scripts/docs.sh servir   -> serves the site on http://127.0.0.1:8000, rebuilding on save
# The site needs no Odoo, only Graphviz (`dot`): Sphinx runs with uv, or with the packages of
# docs/requirements.txt already installed (then `servir` serves the built site, without rebuilding).
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
sphinx() {  # sphinx <program> [extra uv arguments] -- <arguments of the program>
  local program="$1"; shift
  local extra=()
  while [ "$1" != "--" ]; do extra+=("$1"); shift; done
  shift
  if command -v uv >/dev/null; then
    uv run --no-project --with-requirements docs/requirements.txt "${extra[@]}" "$program" "$@"
  else
    command "$program" "$@"
  fi
}
case "${1:-}" in
  sitio)
    cd "$HERE" && sphinx sphinx-build -- -W --keep-going docs docs/_build/html
    echo "Sitio: $HERE/docs/_build/html/index.html"; exit ;;
  servir)
    cd "$HERE"
    if command -v uv >/dev/null; then
      sphinx sphinx-autobuild --with sphinx-autobuild -- docs docs/_build/html --host 127.0.0.1 --port 8000
    else
      sphinx sphinx-build -- docs docs/_build/html && python3 -m http.server 8000 --bind 127.0.0.1 -d docs/_build/html
    fi
    exit ;;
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
