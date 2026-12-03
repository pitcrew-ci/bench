#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
fetch_src
# Fill a template cache once. up.sh copies it into the data folder of each run.
mkdir -p "$BENCH_WORK/template"
cd "$BENCH_WORK/src" || exit 1
export GOCACHE="$BENCH_WORK/template/gocache" GOMODCACHE="$BENCH_WORK/template/gomod" GOFLAGS=-modcacherw
go build ./...
go test -count=1 -run '^$' ./...
