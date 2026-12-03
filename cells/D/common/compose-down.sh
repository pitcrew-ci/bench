#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
export_images "${COMPOSE_IMAGES[@]}"
docker compose -p bench -f "$BENCH_CELL_DIR/compose.yaml" down -v --remove-orphans
