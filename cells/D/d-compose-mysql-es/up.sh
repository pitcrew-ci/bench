#!/usr/bin/env bash
# shellcheck disable=SC2034,SC2191
set -euo pipefail
COMPOSE_IMAGES=(BENCH_MYSQL_IMAGE=mysql BENCH_ES_IMAGE=elasticsearch)
PRESET_MAP=(mysql=mysql elasticsearch=elasticsearch)
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/compose-up.sh"
