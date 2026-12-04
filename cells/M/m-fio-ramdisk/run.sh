#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
# Random writes of 4 KiB, with an fsync after each 32 writes.
fio --name=w --directory="$BENCH_FIO_DIR" --size="$BENCH_FIO_SIZE" --bs=4k \
  --rw=randwrite --ioengine=sync --fsync=32 --output="$BENCH_RUN_DIR/fio.txt"
