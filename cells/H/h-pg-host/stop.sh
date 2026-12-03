#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
# The harness runs this hook before it unmounts the tmpfs. A fast stop lets
# the server processes end, so that the unmount does not fail with "busy".
"$PGBIN/pg_ctl" -D "$PGDATA" -m fast -w stop >/dev/null 2>&1 || true
