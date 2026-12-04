#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
fetch_src
cd "$BENCH_WORK/src/tests"
# The tests module lacks some go.sum lines. The tidy step adds them in the work folder.
go mod tidy
go mod download
# The compose stack starts in up.sh. Pull the images here.
root=$(cd "$BENCH_CELL_DIR/../../.." && pwd)
BENCH_PG_IMAGE=$(python3 -c 'import json,sys; e=json.load(open(sys.argv[1]))["postgres"]; print(e["image"]+"@"+e["digest"])' "$root/images.lock.json")
export BENCH_PG_IMAGE
docker compose -f "$BENCH_CELL_DIR/compose.yaml" pull -q
