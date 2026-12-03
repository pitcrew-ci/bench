#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
test "$(cat "$BENCH_RUN_DIR/rc")" -eq 137
