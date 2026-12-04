#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
cd "$BENCH_WORK/src"
export DB_CONNECTION=mysql DB_HOST=127.0.0.1 DB_PORT="$port" DB_USERNAME=root DB_PASSWORD="" DB_DATABASE=forge
# SchemaBuilderSchemaNameTest needs more of the MySQL setup than this cell has.
vendor/bin/phpunit --exclude-filter SchemaBuilderSchemaNameTest tests/Integration/Database
