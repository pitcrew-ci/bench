#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
docker build --no-cache -q -t "bench-n-docker-build:$BENCH_VARIANT" "$BENCH_WORK/ctx" > /dev/null
