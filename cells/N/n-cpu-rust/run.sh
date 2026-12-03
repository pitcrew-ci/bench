#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
cd "$BENCH_WORK/src" || exit 1
export CARGO_TARGET_DIR="$BENCH_WORK/data/target"
cargo build --release --locked --offline
