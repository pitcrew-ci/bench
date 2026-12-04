#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
export PGDATABASE=bench
"$PGBIN/pgbench" -i -q -s "$BENCH_PG_SCALE"
"$PGBIN/pgbench" -c 1 -j 1 -t "$BENCH_PG_TRANSACTIONS" > "$BENCH_RUN_DIR/pgbench.txt"
# The tps of pgbench goes into the span of the run as pitcrew.bench.metric.tps.
tps=$(sed -n 's/^tps = \([0-9.]*\).*/\1/p' "$BENCH_RUN_DIR/pgbench.txt" | head -n 1)
if [ -n "$tps" ]; then
  echo "tps $tps" > "$BENCH_RUN_DIR/metrics.txt"
fi
