#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$BENCH_CELL_DIR/../../.." && pwd)
BENCH_PG_IMAGE=$(python3 -c 'import json,sys; e=json.load(open(sys.argv[1]))["postgres"]; print(e["image"]+"@"+e["digest"])' "$root/images.lock.json")
export BENCH_PG_IMAGE
docker compose -p bench -f "$BENCH_CELL_DIR/compose.yaml" down -v --remove-orphans
