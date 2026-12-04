#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
# The harness mounts the RAM disk of the variant tmpfs before this hook.
rm -rf "$BENCH_FIO_DIR"
mkdir -p "$BENCH_FIO_DIR"
