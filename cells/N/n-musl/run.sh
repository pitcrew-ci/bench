#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
ref=$(image_ref alpine)
musl=$(cat "$BENCH_WORK/musl/preload.txt")
host_musl="$BENCH_WORK/musl/${musl#/m/}"
set +e
case "$BENCH_VARIANT" in
  glibc-lib-in-musl-program)
    docker run --rm -v "$(dirname "$LD_PRELOAD"):/lib-nosync:ro" \
      -e "LD_PRELOAD=/lib-nosync/$(basename "$LD_PRELOAD")" "$ref" true 2> "$BENCH_RUN_DIR/err.txt"
    echo "$?" > "$BENCH_RUN_DIR/rc"
    ;;
  musl-lib-in-glibc-program)
    env "LD_PRELOAD=$host_musl" /bin/true 2> "$BENCH_RUN_DIR/err.txt"
    echo "$?" > "$BENCH_RUN_DIR/rc"
    ;;
  container-job-alpine)
    rm -f "$BENCH_WORK/musl/rec"/*
    docker run --rm -u 0:0 -v "$BENCH_WORK/musl:/m" -e "LD_PRELOAD=$musl" -e NOSYNC_MODE=count -e NOSYNC_DIR=/m/rec "$ref" \
      sh -c 'apk add -q sqlite > /dev/null && cd /tmp && sqlite3 t.db "create table t (v text)" && for i in $(seq 1 100); do sqlite3 t.db "insert into t values ($i)"; done' \
      2> "$BENCH_RUN_DIR/err.txt"
    echo "$?" > "$BENCH_RUN_DIR/rc"
    ;;
esac
