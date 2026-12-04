#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
fetch_src
cd "$BENCH_WORK/src"
npm ci --legacy-peer-deps --loglevel=error
npm run build --loglevel=error
rm -rf node_modules dist
