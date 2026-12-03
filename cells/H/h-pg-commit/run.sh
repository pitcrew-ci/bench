#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
export PGDATABASE=bench
# One INSERT in each transaction: the run is bound by the commit.
"$PGBIN/psql" -q -v ON_ERROR_STOP=1 -c "CREATE TABLE bench_ins (id serial PRIMARY KEY, v text)"
"$PGBIN/pgbench" -n -f "$BENCH_CELL_DIR/insert.sql" -c 1 -j 1 -t "$BENCH_PG_INSERTS" >/dev/null
