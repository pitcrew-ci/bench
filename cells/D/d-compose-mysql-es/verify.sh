#!/usr/bin/env bash
set -euo pipefail
for f in "$BENCH_RUN_DIR"/result-*.txt; do
  ok=$(sed -n 's/^cases_ok=//p' "$f")
  cases=$(sed -n 's/^cases=//p' "$f")
  test -n "$ok" && test "$ok" = "$cases"
done
