#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
id=$(svc_id)
if [ -n "$id" ]; then
  docker pause "$id" >/dev/null 2>&1 || true
fi
