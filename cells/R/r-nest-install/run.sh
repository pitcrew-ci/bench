#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
cd "$BENCH_WORK/src"
rm -rf node_modules dist
npm ci --legacy-peer-deps --loglevel=error
npm run build --loglevel=error
