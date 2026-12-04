#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
export PGHOST=127.0.0.1 PGPORT="$port" PGUSER=postgres PGPASSWORD=postgres
cd "$BENCH_WORK/src"
"$BENCH_WORK/venv/bin/python" -m pytest --dburi "postgresql+psycopg://postgres:postgres@127.0.0.1:$(svc_port)/test" -n 4 -k "not TwoPhaseCommit" --deselect test/dialect/postgresql/test_dialect.py::BackendDialectTest test/dialect/postgresql test/sql test/engine test/base
