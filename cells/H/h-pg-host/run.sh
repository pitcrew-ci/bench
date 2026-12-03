#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
export PGDATABASE=bench
"$PGBIN/pgbench" -i -q -s "$BENCH_PG_SCALE"
"$PGBIN/pgbench" -c 1 -j 1 -t "$BENCH_PG_TRANSACTIONS" >/dev/null
for i in $(seq 1 "$BENCH_PG_TABLES"); do
  "$PGBIN/psql" -q -v ON_ERROR_STOP=1 \
    -c "CREATE TABLE bench_t$i (id int PRIMARY KEY, v text)" \
    -c "CREATE INDEX bench_t${i}_v ON bench_t$i (v)"
done
