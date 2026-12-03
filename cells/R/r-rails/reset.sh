#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
export PGHOST=127.0.0.1 PGPORT="$port" PGUSER=postgres PGPASSWORD=postgres
createdb -h 127.0.0.1 -p "$port" -U postgres activerecord_unittest 2>/dev/null || true
createdb -h 127.0.0.1 -p "$port" -U postgres activerecord_unittest2 2>/dev/null || true
