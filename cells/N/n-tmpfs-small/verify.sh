#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
grep -q 'No space left on device' "$BENCH_RUN_DIR/dd.txt"
