#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
if mountpoint -q "$BENCH_WORK/data"; then
  sudo -n umount "$BENCH_WORK/data" || true
fi
sudo -n dmsetup remove benchcrash 2> /dev/null || true
if [ -f "$BENCH_WORK/crash.loop" ]; then
  sudo -n losetup -d "$(cat "$BENCH_WORK/crash.loop")" || true
fi
rm -rf "$BENCH_WORK/data" "$BENCH_WORK/crash.img"
