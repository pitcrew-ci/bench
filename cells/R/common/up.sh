#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
id=$(svc_id)
if [ -n "$id" ]; then
  docker unpause "$id" >/dev/null
fi
if [ -f "$BENCH_CELL_DIR/reset.sh" ]; then
  bash "$BENCH_CELL_DIR/reset.sh"
fi
