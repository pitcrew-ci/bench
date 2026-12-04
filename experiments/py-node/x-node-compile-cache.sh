#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x-node-compile-cache: the V8 compile cache of Node (NODE_COMPILE_CACHE=DIR).
# Variants: off (no variable), cold (an empty folder at the start of each pipeline, so only
# later processes in the same pipeline can use it), warm (a folder that an earlier pipeline
# filled, as after a restore with actions/cache; the download time is not in the numbers).
# Pipeline (X_WL picks a part): starts (10 x tsc --version and eslint --version),
# typeorm-lint, nest-build, nest-test.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
# shellcheck source=node-prep.sh
source "$PN_DIR/node-prep.sh"
E=x-node-compile-cache
X_WL="${X_WL:-starts typeorm-lint nest-build nest-test}"
unset NODE_COMPILE_CACHE NODE_DISABLE_COMPILE_CACHE
pn_facts
node_prep
COLD="$WORK/ncc-cold"
WARM="$WORK/ncc-warm"

run_v() {
  # run_v <variant> <function>
  case "$1" in
    off) "$2" ;;
    cold) NODE_COMPILE_CACHE="$COLD" "$2" ;;
    warm) NODE_COMPILE_CACHE="$WARM" "$2" ;;
  esac
}
export COLD WARM
export -f run_v

pipeline() {
  # pipeline <variant> <round or 0 for no output>
  local v="$1" r="$2" w t0
  t0=$(now_ms)
  if [ "$v" = cold ]; then rm -rf "$COLD"; fi
  for w in $X_WL; do
    pre "$w"
    if [ "$r" -gt 0 ]; then
      timed_rss "$E" "$v" "${w//-/_}_ms" run_v "$v" "$(fn "$w")" || true
    else
      run_v "$v" "$(fn "$w")" || note "warmup_fail $v $w"
    fi
  done
  if [ "$r" -gt 0 ]; then emit "$E" "$v" pipeline_ms $(($(now_ms) - t0)); fi
}

# Warm-up of the page cache, and the fill of the warm folder (not timed).
pipeline off 0
rm -rf "$WARM"
pipeline warm 0
note "verify warm_cache_files=$(find "$WARM" -type f | wc -l) warm_cache_mb=$(du -sm "$WARM" | cut -f1)"
tar -C "$WORK" -cf - ncc-warm | zstd -q -T0 -o "$WORK/ncc-warm.tar.zst"
mkdir -p "$WORK/untar"
t0=$(now_ms)
tar -C "$WORK/untar" -I zstd -xf "$WORK/ncc-warm.tar.zst"
note "verify warm_cache_archive_bytes=$(stat -c %s "$WORK/ncc-warm.tar.zst") local_extract_ms=$(($(now_ms) - t0))"
rm -rf "$WORK/untar"

# Check that the cache is active: the folder that Node reports, and the debug lines of
# the second of two starts with an empty folder.
rm -rf "$WORK/ncc-chk"
d=$(NODE_COMPILE_CACHE="$WORK/ncc-chk" node -p "require('module').getCompileCacheDir ? require('module').getCompileCacheDir() : 'no-api'")
(cd "$TYPEORM" && NODE_COMPILE_CACHE="$WORK/ncc-chk" node node_modules/typescript/bin/tsc --version >/dev/null)
dbg=$( (cd "$TYPEORM" && NODE_COMPILE_CACHE="$WORK/ncc-chk" NODE_DEBUG_NATIVE=COMPILE_CACHE node node_modules/typescript/bin/tsc --version) 2>&1 || true)
note "verify dir=$d debug_lines=$(wc -l <<<"$dbg") accepted=$(grep -ci 'accept' <<<"$dbg" || true) rejected=$(grep -ciE 'reject|mismatch|fail' <<<"$dbg" || true)"
printf '%s\n' "$dbg" | head -5

for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" off cold warm); do
    pipeline "$v" "$r"
  done
done
note "verify cold_cache_files_end=$(find "$COLD" -type f | wc -l)"
