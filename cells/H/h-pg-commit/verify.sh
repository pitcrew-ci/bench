#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
export PGDATABASE=bench
rows=$("$PGBIN/psql" -At -c "SELECT count(*) FROM bench_ins")
test "$rows" = "$BENCH_PG_INSERTS"
