#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
uv_version=$(lock_value uv)
python3 -m venv "$BENCH_WORK/uvtool"
"$BENCH_WORK/uvtool/bin/pip" install -q "uv==$uv_version"
# Fill both caches once, in a throw-away venv.
req="$BENCH_CELL_DIR/../../D/d-tc-python/requirements.txt"
python3 -m venv "$BENCH_WORK/fill"
PIP_CACHE_DIR="$BENCH_WORK/pipcache" "$BENCH_WORK/fill/bin/pip" install -q --require-hashes -r "$req"
UV_CACHE_DIR="$BENCH_WORK/uvcache" "$BENCH_WORK/uvtool/bin/uv" pip install -q --python "$BENCH_WORK/fill/bin/python" --require-hashes -r "$req"
rm -rf "$BENCH_WORK/fill"
