#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$BENCH_CELL_DIR/../../.." && pwd)
py="$BENCH_WORK/venv/bin/python"
BENCH_DRIVER_PORT=13306 BENCH_S_CASES=400 BENCH_RESULT_FILE="$BENCH_RUN_DIR/result-mysql.txt" "$py" "$root/cells/S/s-mysql/driver.py"
BENCH_DRIVER_PORT=19200 BENCH_S_CASES=120 BENCH_RESULT_FILE="$BENCH_RUN_DIR/result-es.txt" "$py" "$root/cells/S/s-elasticsearch/driver.py"
