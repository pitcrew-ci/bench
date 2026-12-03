#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
cd "$BENCH_WORK/src" || exit 1
# The C extensions are off, so that the Python code of the project is the workload.
DISABLE_SQLALCHEMY_CEXT=1 "$BENCH_WORK/venv-$BENCH_VARIANT/bin/python" -m pytest test/base test/sql -q -p no:cacheprovider -x
