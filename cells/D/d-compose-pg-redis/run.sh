#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$BENCH_CELL_DIR/../../.." && pwd)
py="$BENCH_WORK/venv/bin/python"
BENCH_DRIVER_PORT=15432 BENCH_S_CASES=1200 BENCH_RESULT_FILE="$BENCH_RUN_DIR/result-pg.txt" "$py" "$root/cells/S/s-postgres/driver.py"
BENCH_DRIVER_PORT=16379 BENCH_S_CASES=1200 BENCH_RESULT_FILE="$BENCH_RUN_DIR/result-redis.txt" "$py" "$root/cells/S/s-redis/driver.py"
