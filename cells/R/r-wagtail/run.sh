#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
export PGHOST=127.0.0.1 PGPORT="$port" PGUSER=postgres PGPASSWORD=postgres
cd "$BENCH_WORK/src"
export DATABASE_ENGINE=django.db.backends.postgresql DATABASE_HOST=127.0.0.1 DATABASE_PORT="$port" DATABASE_USER=postgres DATABASE_PASSWORD=postgres DATABASE_NAME=wagtail
"$BENCH_WORK/venv/bin/python" runtests.py --noinput --parallel=4 wagtail.tests wagtail.models
