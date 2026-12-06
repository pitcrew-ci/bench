#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
root=$(repo_root)
cd "$BENCH_CELL_DIR"
mvn -B -q dependency:go-offline
# Surefire 3.6 does not fetch its JUnit provider in go-offline. Fetch it with its dependencies.
mvn -B -q dependency:get -Dartifact=org.apache.maven.surefire:surefire-junit-platform:3.6.1
mvn -B -q test-compile
docker pull -q "$(lock_value "$root" postgres)" >/dev/null
docker pull -q "$(lock_value "$root" mysql)" >/dev/null
