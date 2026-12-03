# shellcheck shell=bash
# Helpers of the suite D hooks. Source this file.
lock_value() {
  python3 - "$1" "$2" <<'PY'
import json, sys
entry = json.load(open(sys.argv[1] + "/images.lock.json"))[sys.argv[2]]
print("%s@%s" % (entry["image"], entry["digest"]))
PY
}
repo_root() {
  cd "$BENCH_CELL_DIR/../../.." && pwd
}
# Write the preset file of the variant, or remove it.
write_preset() {
  # $1 = output file, rest = pitname[@version]=key
  local out=$1
  shift
  if [ "$BENCH_VARIANT" = "preset-code" ]; then
    python3 "$BENCH_CELL_DIR/../common/preset2.py" json "$out" "$@"
  else
    rm -f "$out"
  fi
}
# Export the image variables of a compose cell. $1 = list of NAME=lockkey.
export_images() {
  local root pair
  root=$(repo_root)
  for pair in "$@"; do
    export "${pair%%=*}=$(lock_value "$root" "${pair#*=}")"
  done
}
