#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
uv_version=$(lock_value uv)
python3 -m venv "$BENCH_WORK/uvtool"
"$BENCH_WORK/uvtool/bin/pip" install -q "uv==$uv_version"
