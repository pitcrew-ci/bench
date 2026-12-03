#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
rm -rf "$BENCH_RUN_DIR/venv" "$BENCH_RUN_DIR/pipcache" "$BENCH_RUN_DIR/uvcache"
