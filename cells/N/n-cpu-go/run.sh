#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
cd "$BENCH_WORK/src" || exit 1
export GOMODCACHE="$BENCH_WORK/modcache" GOCACHE="$BENCH_WORK/data/gocache" GOFLAGS=-mod=mod
go build -o "$BENCH_WORK/data/hugo" .
