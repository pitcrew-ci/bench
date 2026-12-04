#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
test -f "$BENCH_FIO_DIR/w.0.0"
grep -q "err= 0" "$BENCH_RUN_DIR/fio.txt"
