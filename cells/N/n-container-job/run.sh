#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
if command -v sudo > /dev/null; then
  echo "this cell needs a job with no sudo program" >&2
  exit 3
fi
pit_private --profile fast --nosync skip --tmpfs "$BENCH_WORK/ct:64m"
