#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
# The cell sets COMPOSE_IMAGES and PRESET_MAP in its own up.sh.
export_images "${COMPOSE_IMAGES[@]}"
args=(-p bench -f "$BENCH_CELL_DIR/compose.yaml")
if [ "$BENCH_VARIANT" = "preset" ]; then
  python3 "$BENCH_CELL_DIR/../common/preset2.py" override "$BENCH_RUN_DIR/pit.yaml" "${PRESET_MAP[@]}"
  args+=(-f "$BENCH_RUN_DIR/pit.yaml")
fi
docker compose "${args[@]}" up -d --wait
