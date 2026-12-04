#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
pit_exec -- "$BENCH_GO_BIN" "$BENCH_RUN_DIR/files" "$BENCH_GO_FILES"
