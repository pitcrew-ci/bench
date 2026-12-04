#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/env.sh"
# The harness does not time this step. The binary is not a system program and
# has no hardened runtime, so pit undercut exec can insert the library.
cd "$BENCH_CELL_DIR"
go build -o "$BENCH_GO_BIN" ./main.go
