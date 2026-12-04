#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
# The Homebrew python3 is a launcher. --inherit keeps the library for the real
# python program that it starts.
pit_exec --inherit -- "$(brew_python)" "$BENCH_CELL_DIR/workload.py" run
