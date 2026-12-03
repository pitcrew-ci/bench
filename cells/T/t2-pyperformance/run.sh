#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
cd "$BENCH_WORK/pf-$BENCH_VARIANT" || exit 1
"$BENCH_WORK/venv-$BENCH_VARIANT/bin/pyperformance" run -b nbody,richards,float --fast -o "$BENCH_RUN_DIR/pf.json"
