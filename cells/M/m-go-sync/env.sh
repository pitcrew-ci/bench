# shellcheck shell=bash
# Shared settings of the hooks of m-go-sync. Source this file.
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
export BENCH_GO_BIN="$BENCH_WORK/gosync.bin"
export BENCH_GO_FILES="${BENCH_GO_FILES:-3000}"
