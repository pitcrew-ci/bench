#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
data_dir
cp -R "$BENCH_WORK/template/." "$BENCH_WORK/data/"
