#!/usr/bin/env bash
# shellcheck disable=SC2034,SC2191
set -euo pipefail
COMPOSE_IMAGES=(BENCH_PG_IMAGE=postgres BENCH_REDIS_IMAGE=redis)
PRESET_MAP=(postgres@19=pg redis=redis)
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/compose-up.sh"
