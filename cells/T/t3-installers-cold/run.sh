#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
req="$BENCH_CELL_DIR/../../D/d-tc-python/requirements.txt"
case "$BENCH_VARIANT" in
  off)
    PIP_CACHE_DIR="$BENCH_RUN_DIR/pipcache" "$BENCH_RUN_DIR/venv/bin/pip" install -q --require-hashes -r "$req"
    ;;
  uv)
    UV_CACHE_DIR="$BENCH_RUN_DIR/uvcache" "$BENCH_WORK/uvtool/bin/uv" pip install -q --python "$BENCH_RUN_DIR/venv/bin/python" --require-hashes -r "$req"
    ;;
esac
