#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
export PGHOST=127.0.0.1 PGPORT="$port" PGUSER=postgres PGPASSWORD=postgres
PGPASSWORD=postgres dropdb -h 127.0.0.1 -p "$port" -U postgres --if-exists test
PGPASSWORD=postgres createdb -h 127.0.0.1 -p "$port" -U postgres test
for s in test_schema test_schema_2; do PGPASSWORD=postgres psql -h 127.0.0.1 -p "$port" -U postgres -d test -q -c "CREATE SCHEMA $s"; done
