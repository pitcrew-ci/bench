#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
sudo -n rm -f "$BENCH_RUN_DIR/bench.db"
