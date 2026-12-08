#!/usr/bin/env bash
# Translation workflow for iso_sgc (source strings are English, Spanish lives in i18n/es_AR.po).
#   scripts/i18n.sh pot      regenerate i18n/iso_sgc.pot from the code (do this after adding/changing strings)
#   scripts/i18n.sh update   merge i18n/iso_sgc.pot into i18n/es_AR.po keeping existing translations; new strings
#                            come out empty (needs msgmerge, from gettext; run `pot` first)
#                            -> translate them, then `scripts/test-odoo.sh` (test_translation fails while any is empty)
set -euo pipefail
HERE="$(cd "$(dirname "$0")/.." && pwd)"
# The module lives at the repo root: expose it as `iso_sgc` in a throw-away addons dir that goes FIRST in the
# addons path, so a different `iso_sgc` in the Odoo checkout (e.g. an old symlink) cannot shadow this code.
LINK="$(mktemp -d)"
ln -s "$HERE" "$LINK/iso_sgc"
ODOO_DIR="${ODOO_DIR:-$HOME/odoo_sv/odoo}"
MODE="${1:-pot}"
if [ "$MODE" = "update" ]; then
  # Not an Odoo export: that one drops the translations of every term the database did not load.
  msgmerge --quiet --no-fuzzy-matching --no-wrap --update --backup=none "$HERE/i18n/es_AR.po" "$HERE/i18n/iso_sgc.pot"
  rm -rf "$LINK"
  echo "done: update"
  exit 0
fi
DB="iso_sgc_i18n_$$"; DATA="$(mktemp -d)"
cleanup() { dropdb --force --if-exists "$DB" 2>/dev/null || true; rm -rf "$DATA" "$LINK"; }
trap cleanup EXIT
PORT="$(python3 -c 'import socket;s=socket.socket();s.bind(("127.0.0.1",0));print(s.getsockname()[1])')"
ADDONS="$LINK,$ODOO_DIR/addons,$ODOO_DIR/odoo/addons"
cd "$ODOO_DIR"
run() { .venv/bin/python odoo-bin --addons-path="$ADDONS" --data-dir="$DATA" --http-port="$PORT" --log-level=warn "$@"; }
# the i18n subcommand only accepts --addons-path before it and its own options after it
i18n() { .venv/bin/python odoo-bin --addons-path="$ADDONS" i18n "$@"; }
# install the module (with Spanish loaded so existing translations are read from i18n/es_AR.po)
run -d "$DB" -i iso_sgc --stop-after-init --without-demo >/dev/null
i18n export -d "$DB" -l pot -o "$HERE/i18n/iso_sgc.pot" iso_sgc
echo "done: $MODE"
