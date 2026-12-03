#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
"$BENCH_RUN_DIR/venv/bin/python" -c "import testcontainers, pytest"
