#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
fetch_src
cd "$BENCH_WORK/src" || exit 1
# The upstream CI removes the examples first. Node 26 does not ship corepack, so pnpm comes from npm.
pnpm_version=$(python3 -c 'import json; print(json.load(open("package.json"))["packageManager"].split("@")[1].split("+")[0])')
npm install --silent --no-audit --no-fund --prefix "$BENCH_WORK/pnpm-tool" "pnpm@$pnpm_version"
export PATH="$BENCH_WORK/pnpm-tool/node_modules/.bin:$PATH"
rm --recursive --force examples/ tests/test-projects/
PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1 pnpm install --frozen-lockfile
pnpm run build
pause_all
