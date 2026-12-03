#!/usr/bin/env bash
set -euo pipefail
exec python3 "$BENCH_CELL_DIR/workload.py" verify
