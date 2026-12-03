#!/usr/bin/env bash
set -euo pipefail
sleep 0.1
printf '%s' "${LD_PRELOAD:-}" > "$BENCH_RUN_DIR/env.txt"
if [ "${BENCH_FAIL:-}" = "1" ] && [ "$BENCH_VARIANT" = "nosync" ]; then
  exit 3
fi
if [ "${BENCH_LEAK:-}" = "1" ] && [ "$BENCH_VARIANT" = "off" ]; then
  mkdir -p "$BENCH_RUN_DIR/nosync"
  printf 'nosync-record 1\nfsync 00000000000000000007 00000000000000000000\n' > "$BENCH_RUN_DIR/nosync/leak.rec"
fi
