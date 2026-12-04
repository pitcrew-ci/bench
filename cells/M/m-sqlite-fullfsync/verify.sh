#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
exec "$(brew_python)" "$BENCH_CELL_DIR/workload.py" verify
