#!/usr/bin/env bash
set -euo pipefail
# DEBUG (branch debug/pg-host): the harness runs this hook before the umount.
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
"$PGBIN/pg_ctl" -D "$PGDATA" -m fast -w stop >/dev/null 2>&1 || true
