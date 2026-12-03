#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
exec python3 "$BENCH_CELL_DIR/workload.py" verify
