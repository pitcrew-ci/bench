#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
export PGDATABASE=bench
tables=$("$PGBIN/psql" -At -c "SELECT count(*) FROM pg_tables WHERE tablename LIKE 'bench_t%'")
accounts=$("$PGBIN/psql" -At -c "SELECT count(*) FROM pgbench_accounts")
test "$tables" = "$BENCH_PG_TABLES"
test "$accounts" = "$((BENCH_PG_SCALE * 100000))"
