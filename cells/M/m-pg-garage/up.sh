#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
mkdir -p "$BENCH_WORK/data"
rm -rf "$PGDATA"
"$PGBIN/initdb" -D "$PGDATA" -U "$PGUSER" --auth=trust >"$BENCH_RUN_DIR/initdb.log" 2>&1
if [ "$BENCH_VARIANT" = garage ]; then
  cat "$BENCH_WORK/garage.conf" >> "$PGDATA/postgresql.conf"
fi
opts="-c listen_addresses= -c unix_socket_directories=$BENCH_RUN_DIR -c port=$PGPORT"
if [ -n "${PIT_NOSYNC_LIB:-}" ]; then
  # pg_ctl is a launcher through /bin/sh. pit inserts the library into the
  # postgres program only when pit starts it.
  # shellcheck disable=SC2086
  nohup "$BENCH_PIT" undercut exec -- "$PGBIN/postgres" -D "$PGDATA" $opts \
    >"$BENCH_RUN_DIR/postgres.log" 2>&1 </dev/null &
  for _ in $(seq 1 60); do
    if "$PGBIN/pg_isready" -q; then
      break
    fi
    sleep 1
  done
  "$PGBIN/pg_isready" -q
else
  "$PGBIN/pg_ctl" -D "$PGDATA" -w -l "$BENCH_RUN_DIR/postgres.log" -o "$opts" start >/dev/null
fi
"$PGBIN/psql" -d postgres -q -c "CREATE DATABASE bench"
