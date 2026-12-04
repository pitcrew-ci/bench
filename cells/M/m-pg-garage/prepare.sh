#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
for tool in initdb pg_ctl pg_isready postgres pgbench psql; do
  test -x "$PGBIN/$tool" || { echo "missing $PGBIN/$tool" >&2; exit 1; }
done
# The settings of the variant garage. The comment lines of pit are not settings.
"$BENCH_PIT" garage preset postgres --format conf | grep -v '^#' > "$BENCH_WORK/garage.conf"
cat "$BENCH_WORK/garage.conf"
