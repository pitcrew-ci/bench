#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
export PGDATABASE=bench
accounts=$("$PGBIN/psql" -At -c "SELECT count(*) FROM pgbench_accounts")
history=$("$PGBIN/psql" -At -c "SELECT count(*) FROM pgbench_history")
test "$accounts" = "$((BENCH_PG_SCALE * 100000))"
test "$history" = "$BENCH_PG_TRANSACTIONS"
