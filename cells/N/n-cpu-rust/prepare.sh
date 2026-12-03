#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
fetch_src
cd "$BENCH_WORK/src" || exit 1
cargo fetch --locked
