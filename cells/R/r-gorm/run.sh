#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
cd "$BENCH_WORK/src/tests"
GORM_DIALECT=postgres GORM_DSN="host=127.0.0.1 user=gorm password=gorm dbname=gorm port=19920 sslmode=disable TimeZone=Asia/Shanghai" go test ./... -count=1 -skip '^TestInvalidCachedPlanSimpleProtocol$'
