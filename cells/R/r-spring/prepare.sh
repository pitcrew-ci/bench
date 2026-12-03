#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
fetch_src
cd "$BENCH_WORK/src"
./mvnw -B -q -DskipTests -pl spring-data-jdbc -am install
# Pull the Testcontainers images here, so that no run has a pull in its time.
