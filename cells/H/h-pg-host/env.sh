# shellcheck shell=bash
# Shared settings of the hooks of h-pg-host. Source this file.
# PostgreSQL comes from the runner image. It runs as the runner user.
PGBIN=$(find /usr/lib/postgresql -maxdepth 2 -name bin -type d | sort -V | tail -n 1)
export PGBIN
export PGDATA="$BENCH_WORK/data/pg"
export PGPORT=54329
export PGHOST="${BENCH_RUN_DIR:-}"
export PGUSER=bench
# Sizes. The smoke run on a runner checks them again.
export BENCH_PG_SCALE="${BENCH_PG_SCALE:-10}"
export BENCH_PG_TRANSACTIONS="${BENCH_PG_TRANSACTIONS:-20000}"
export BENCH_PG_TABLES="${BENCH_PG_TABLES:-200}"
