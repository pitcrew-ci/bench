#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
pit_private --profile fast --nosync off --tmpfs "$BENCH_WORK/small:64m"
# dd must fail. The text of the error is the result.
set +e
dd if=/dev/zero of="$BENCH_WORK/small/f" bs=1M count=200 2> "$BENCH_RUN_DIR/dd.txt"
echo "$?" > "$BENCH_RUN_DIR/dd.rc"
