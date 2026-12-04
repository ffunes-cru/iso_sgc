#!/usr/bin/env bash
# Screenshots of the main screens with Odoo's own headless Chrome, on a throw-away database.
#   scripts/screens.sh [DIR]                 -> images in DIR (default ./capturas)
#   ISO_LANG=es_AR scripts/screens.sh DIR    -> in Spanish
# Needs Google Chrome or Chromium. It runs tests/test_screens.py, which is skipped in the normal suite.
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
OUT="$(mkdir -p "${1:-capturas}" && cd "${1:-capturas}" && pwd)"
LINK="$(mktemp -d)"   # expose the repo as `iso_sgc`, first in the addons path (see test-odoo.sh)
ln -s "$HERE" "$LINK/iso_sgc"
ODOO_DIR="${ODOO_DIR:-$HOME/odoo_sv/odoo}"
DB="test_isosgc_screens_$$"; DATA="$(mktemp -d)"; LOG="$(mktemp)"
cleanup() { dropdb --force --if-exists "$DB" 2>/dev/null || true; rm -rf "$DATA" "$LINK" "$LOG"; }
trap cleanup EXIT
PORT="$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')"
LANG_CODE="${ISO_LANG:-en_US}"
cd "$ODOO_DIR"
ISO_SCREENS=1 ISO_LANG="$LANG_CODE" .venv/bin/python odoo-bin -d "$DB" \
  --addons-path="$LINK,$ODOO_DIR/addons,$ODOO_DIR/odoo/addons" --data-dir="$DATA" \
  -i iso_sgc --load-language="$LANG_CODE" --test-tags=iso_screens --stop-after-init --without-demo \
  --http-interface=127.0.0.1 --http-port="$PORT" --screenshots="$OUT" --log-level=test >"$LOG" 2>&1 || true
if ! grep -q " 0 failed, 0 error(s)" "$LOG"; then tail -30 "$LOG"; echo "SCREENSHOTS FAILED"; exit 1; fi
echo "Capturas en $OUT: $(find "$OUT" -name '*.png' | wc -l)"
