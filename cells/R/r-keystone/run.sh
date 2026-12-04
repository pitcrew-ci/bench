#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
cd "$BENCH_WORK/src" || exit 1
export PATH="$BENCH_WORK/pnpm-tool/node_modules/.bin:$PATH"
export DATABASE_URL="postgres://postgres:postgres@127.0.0.1:$port/keystone"
# The first of four shards of the upstream API tests, as the upstream CI splits them.
pnpm vitest run tests/api-tests --shard=1/4 --exclude=tests/api-tests/fields/crud.test.ts
