#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
rc=$(cat "$BENCH_RUN_DIR/rc")
case "$BENCH_VARIANT" in
  glibc-lib-in-musl-program)
    test "$rc" -eq 127
    ;;
  musl-lib-in-glibc-program)
    test "$rc" -eq 0
    test "$(wc -l < "$BENCH_RUN_DIR/err.txt")" -eq 1
    ;;
  container-job-alpine)
    test "$rc" -eq 0
    calls=0
    for f in "$BENCH_WORK/musl/rec"/*.rec; do
      [ -e "$f" ] || continue
      while read -r kind n _; do
        case "$kind" in fsync|fdatasync) calls=$((calls + n)) ;; esac
      done < "$f"
    done
    test "$calls" -gt 0
    ;;
esac
