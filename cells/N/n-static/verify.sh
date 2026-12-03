#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
test "$(stat -c %s "$BENCH_WORK/data/f")" -gt 0
if [ "$BENCH_VARIANT" = nosync ]; then
  calls=0
  for f in "$BENCH_RUN_DIR"/nosync/*.rec; do
    [ -e "$f" ] || continue
    while read -r kind n _; do
      case "$kind" in fsync|fdatasync) calls=$((calls + n)) ;; esac
    done < "$f"
  done
  test "$calls" -eq 0
  grep -q 'static binary: LD_PRELOAD has no effect' "$BENCH_WORK/static-check.txt"
fi
