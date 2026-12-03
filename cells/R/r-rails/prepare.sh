#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
fetch_src
cd "$BENCH_WORK/src"
bundle config set --local path "$BENCH_WORK/bundle"
bundle install --jobs 4 --quiet
pause_all
