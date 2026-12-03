# shellcheck shell=bash
# Helpers of the suite T hooks. Source this file.
# fetch_src and upstream_value come from the helpers of suite R.
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../../R/common/lib.sh"

# Print a value of toolchains.lock.json. Arguments: the keys, for example python version.
lock_value() {
  python3 - "$BENCH_CELL_DIR/../../../toolchains.lock.json" "$@" <<'PY'
import json, sys
value = json.load(open(sys.argv[1]))
for key in sys.argv[2:]:
    value = value[key]
print(value)
PY
}

# The Python interpreter of a variant. The variant custom needs BENCH_PY_CUSTOM.
py_of() {
  case "$1" in
    custom) printf '%s/bin/python3' "${BENCH_PY_CUSTOM:?set BENCH_PY_CUSTOM to the prefix of the custom CPython}" ;;
    *) command -v python3 ;;
  esac
}

# The data folder of the variant. The harness mounts a tmpfs on it for a tmpfs variant.
data_dir() {
  mkdir -p "$BENCH_WORK/data"
  find "$BENCH_WORK/data" -mindepth 1 -delete
}
