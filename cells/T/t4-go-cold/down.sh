#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
chmod -R u+w "$BENCH_WORK/data" 2> /dev/null || true
rm -rf "$BENCH_WORK/data"
