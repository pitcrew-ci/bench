#!/usr/bin/env bash
set -euo pipefail
ok=$(sed -n 's/^cases_ok=//p' "$BENCH_RUN_DIR/result.txt")
cases=$(sed -n 's/^cases=//p' "$BENCH_RUN_DIR/result.txt")
test -n "$ok" && test "$ok" = "$cases"
