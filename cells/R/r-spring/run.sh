#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
cd "$BENCH_WORK/src"
./mvnw -B verify -pl spring-data-jdbc -Dtest='*IntegrationTests' -Dsurefire.failIfNoSpecifiedTests=false
