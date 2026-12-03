# shellcheck shell=bash
# h-pg-commit uses the server hooks of h-pg-host. It has its own workload.
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../h-pg-host/env.sh"
export BENCH_PG_INSERTS="${BENCH_PG_INSERTS:-30000}"
