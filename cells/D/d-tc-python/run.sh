#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
root=$(repo_root)
BENCH_PG_IMAGE=$(lock_value "$root" postgres)
BENCH_MONGO_IMAGE=$(lock_value "$root" mongodb)
export BENCH_PG_IMAGE BENCH_MONGO_IMAGE
if [ -f "$BENCH_RUN_DIR/preset.json" ]; then
  export BENCH_PRESET_JSON="$BENCH_RUN_DIR/preset.json"
fi
export TESTCONTAINERS_RYUK_DISABLED=true
cd "$BENCH_CELL_DIR"
"$BENCH_WORK/venv/bin/python" -m pytest -q -p no:cacheprovider test_bench.py
