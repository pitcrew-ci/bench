#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
py=$(brew_python)
test -x "$py" || { echo "missing $py (Homebrew python3)" >&2; exit 1; }
"$py" -c 'import sqlite3; print("sqlite", sqlite3.sqlite_version)'
