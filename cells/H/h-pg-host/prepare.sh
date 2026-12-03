#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
for tool in initdb pg_ctl pgbench psql; do
  test -x "$PGBIN/$tool" || { echo "missing $PGBIN/$tool" >&2; exit 1; }
done
