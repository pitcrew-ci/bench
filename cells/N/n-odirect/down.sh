#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
docker rm -f bench-odirect > /dev/null 2>&1 || true
rm -rf "$BENCH_WORK/data"
