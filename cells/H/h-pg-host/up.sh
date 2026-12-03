#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
# The harness mounts the tmpfs of the variant tmpfs before this hook.
mkdir -p "$BENCH_WORK/data"
rm -rf "$PGDATA"
# DEBUG (branch debug/pg-host): print the file system of the data directory.
echo "DEBUG up variant=$BENCH_VARIANT data_fstype=$(findmnt -n -o FSTYPE -T "$BENCH_WORK/data") tmpfs_mounts_on_data=$(findmnt -n -t tmpfs -o TARGET | grep -c -x "$BENCH_WORK/data")" >&2
"$PGBIN/initdb" -D "$PGDATA" -U "$PGUSER" --auth=trust >"$BENCH_RUN_DIR/initdb.log" 2>&1 || {
  echo "DEBUG initdb failed: $(ls -ld "$BENCH_WORK/data") $(tail -n 3 "$BENCH_RUN_DIR/initdb.log" | tr '\n' ' ')" >&2
  exit 1
}
"$PGBIN/pg_ctl" -D "$PGDATA" -w -l "$BENCH_RUN_DIR/postgres.log" \
  -o "-c listen_addresses= -c unix_socket_directories=$BENCH_RUN_DIR" start >/dev/null
"$PGBIN/psql" -d postgres -q -c "CREATE DATABASE bench"
