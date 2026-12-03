#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
root=$(repo_root)
cd "$BENCH_CELL_DIR"
go mod download
go vet ./... >/dev/null
docker pull -q "$(lock_value "$root" postgres)" >/dev/null
docker pull -q "$(lock_value "$root" mysql)" >/dev/null
