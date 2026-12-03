#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
fetch_src
pytest_version=$(lock_value pytest)
for v in off custom; do
  py=$(py_of "$v")
  "$py" --version > "$BENCH_WORK/python-$v.txt"
  "$py" -m venv "$BENCH_WORK/venv-$v"
  DISABLE_SQLALCHEMY_CEXT=1 "$BENCH_WORK/venv-$v/bin/pip" install -q "pytest==$pytest_version" -e "$BENCH_WORK/src"
done
