#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
fetch_src
cd "$BENCH_WORK/src"
python3 -m venv "$BENCH_WORK/venv"
"$BENCH_WORK/venv/bin/pip" install -q -e ".[testing]" "psycopg[binary]"
pause_all
