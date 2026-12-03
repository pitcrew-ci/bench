#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
test -x "$BENCH_WORK/target-$BENCH_VARIANT/release/rg"
