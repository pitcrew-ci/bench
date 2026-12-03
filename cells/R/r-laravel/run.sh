#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
cd "$BENCH_WORK/src"
export DB_CONNECTION=mysql DB_HOST=127.0.0.1 DB_PORT="$port" DB_USERNAME=root DB_PASSWORD="" DB_DATABASE=forge
vendor/bin/phpunit tests/Integration/Database
