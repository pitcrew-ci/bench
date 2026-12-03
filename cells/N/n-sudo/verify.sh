#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
sudo -n env "BENCH_RUN_DIR=$BENCH_RUN_DIR" python3 "$BENCH_CELL_DIR/../../H/h-sqlite/workload.py" verify
