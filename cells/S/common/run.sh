#!/usr/bin/env bash
set -euo pipefail
exec "$BENCH_WORK/venv/bin/python" "$BENCH_CELL_DIR/driver.py"
