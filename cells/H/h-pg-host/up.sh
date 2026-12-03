#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
# The harness mounts the tmpfs of the variant tmpfs before this hook.
mkdir -p "$BENCH_WORK/data"
rm -rf "$PGDATA"
"$PGBIN/initdb" -D "$PGDATA" -U "$PGUSER" --auth=trust >"$BENCH_RUN_DIR/initdb.log" 2>&1
"$PGBIN/pg_ctl" -D "$PGDATA" -w -l "$BENCH_RUN_DIR/postgres.log" \
  -o "-c listen_addresses= -c unix_socket_directories=$BENCH_RUN_DIR" start >/dev/null
"$PGBIN/psql" -d postgres -q -c "CREATE DATABASE bench"
