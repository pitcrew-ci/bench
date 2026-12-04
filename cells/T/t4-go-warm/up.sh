#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
data_dir
(cd "$BENCH_WORK/template" && tar cf - .) | (cd "$BENCH_WORK/data" && tar xf - --no-same-permissions --no-same-owner)
