#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
export PGHOST=127.0.0.1 PGPORT="$port" PGUSER=postgres PGPASSWORD=postgres
cd "$BENCH_WORK/src"
export DATABASE_URL="postgres://postgres:postgres@127.0.0.1:$port/keystone" TEST_ADAPTER=postgresql
pnpm jest --runInBand tests/api-tests/fields
