#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
python3 "$BENCH_CELL_DIR/../common/records.py" "$BENCH_RUN_DIR/pit/records.json" fork_guard=applied absent:nosync profile:durable
