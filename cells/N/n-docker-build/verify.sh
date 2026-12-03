#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
docker image inspect "bench-n-docker-build:$BENCH_VARIANT" > /dev/null
