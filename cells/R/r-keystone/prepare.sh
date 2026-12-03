#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
fetch_src
cd "$BENCH_WORK/src"
corepack enable
pnpm install --frozen-lockfile
pause_all
