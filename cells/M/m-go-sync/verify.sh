#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
count=$(find "$BENCH_RUN_DIR/files" -type f | wc -l | tr -d ' ')
test "$count" = "$BENCH_GO_FILES"
