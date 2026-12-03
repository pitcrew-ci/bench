#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
docker rmi -f "bench-n-docker-build:$BENCH_VARIANT" > /dev/null 2>&1 || true
