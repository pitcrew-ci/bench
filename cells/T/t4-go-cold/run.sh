#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
cd "$BENCH_WORK/src" || exit 1
export GOCACHE="$BENCH_WORK/data/gocache" GOMODCACHE="$BENCH_WORK/data/gomod" GOFLAGS=-modcacherw
go build ./...
go test -count=1 -run '^$' ./...
