#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
if mountpoint -q "$BENCH_WORK/small"; then
  sudo -n umount "$BENCH_WORK/small"
fi
rmdir "$BENCH_WORK/small" 2> /dev/null || sudo -n rmdir "$BENCH_WORK/small" || true
