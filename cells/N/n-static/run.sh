#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
"$BENCH_WORK/fsyncer" "$BENCH_WORK/data/f" "${BENCH_FSYNCS:-20000}"
