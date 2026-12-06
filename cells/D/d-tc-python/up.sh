#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
write_preset "$BENCH_RUN_DIR/preset.json" postgres@19=postgres mongodb=mongodb
