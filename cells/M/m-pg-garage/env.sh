# shellcheck shell=bash
# Shared settings of the hooks of m-pg-garage. Source this file.
# PostgreSQL 17 comes from Homebrew (brew install postgresql@17). It runs as the runner user.
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
PGBIN="$(brew --prefix postgresql@17)/bin"
export PGBIN
export PGDATA="$BENCH_WORK/data/pg"
export PGPORT=54329
export PGHOST="${BENCH_RUN_DIR:-}"
export PGUSER=bench
# Sizes. One client: each transaction waits for its commit.
export BENCH_PG_SCALE="${BENCH_PG_SCALE:-10}"
export BENCH_PG_TRANSACTIONS="${BENCH_PG_TRANSACTIONS:-5000}"
