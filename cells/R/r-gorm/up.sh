#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$BENCH_CELL_DIR/../../.." && pwd)
BENCH_PG_IMAGE=$(python3 -c 'import json,sys; e=json.load(open(sys.argv[1]))["postgres"]; print(e["image"]+"@"+e["digest"])' "$root/images.lock.json")
export BENCH_PG_IMAGE
args=(-p bench -f "$BENCH_CELL_DIR/compose.yaml")
if [ "$BENCH_VARIANT" = "pit" ]; then
  python3 "$root/cells/D/common/preset2.py" override "$BENCH_RUN_DIR/pit.yaml" postgres@17=pg
  args+=(-f "$BENCH_RUN_DIR/pit.yaml")
fi
docker compose "${args[@]}" up -d --wait
