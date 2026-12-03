#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
version=$(lock_value pyperformance)
for v in off custom; do
  py=$(py_of "$v")
  "$py" -m venv "$BENCH_WORK/venv-$v"
  "$BENCH_WORK/venv-$v/bin/pip" install -q "pyperformance==$version"
  mkdir -p "$BENCH_WORK/pf-$v"
  (cd "$BENCH_WORK/pf-$v" && "$BENCH_WORK/venv-$v/bin/pyperformance" venv create -b nbody,richards,float)
done
