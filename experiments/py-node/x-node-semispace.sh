#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x-node-semispace: a larger V8 young generation for Node tools.
# Variants: off (no NODE_OPTIONS), semi64 and semi128 (--max-semi-space-size in MiB).
# Workloads (X_WL picks a part): nest-build, nest-test, typeorm-tsc, typeorm-lint.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
# shellcheck source=node-prep.sh
source "$PN_DIR/node-prep.sh"
E=x-node-semispace
X_WL="${X_WL:-nest-build nest-test typeorm-tsc typeorm-lint}"
unset NODE_OPTIONS
pn_facts
node_prep

opts() {
  case "$1" in
    off) echo "" ;;
    semi64) echo "--max-semi-space-size=64" ;;
    semi128) echo "--max-semi-space-size=128" ;;
  esac
}
run_v() {
  # run_v <variant> <function>
  local o
  o=$(opts "$1")
  if [ -n "$o" ]; then NODE_OPTIONS="$o" "$2"; else "$2"; fi
}

# Check that the option is active: the size of new space after many short-lived objects,
# and the count of scavenges in one nest build.
for v in off semi64 semi128; do
  ns=$(NODE_OPTIONS="$(opts "$v")" node -e "let a;for(let i=0;i<3e7;i++){a={i,s:'x'+i}};console.log(require('v8').getHeapSpaceStatistics().find(s=>s.space_name==='new_space').space_size)")
  note "verify $v new_space_bytes=$ns"
done
if wl_on nest-build; then
  for v in off semi64 semi128; do
    (cd "$NEST" && node node_modules/typescript/bin/tsc -b --clean packages)
    # --trace-gc is not allowed in NODE_OPTIONS, so give the flags on the command line.
    # shellcheck disable=SC2046
    sc=$( (cd "$NEST" && node $(opts "$v") --trace-gc node_modules/typescript/bin/tsc -b packages 2>&1) | grep -c Scavenge || true)
    note "verify $v nest_build_scavenges=$sc"
  done
fi

export -f opts run_v
# One run of each workload as a warm-up (page cache), not timed.
for w in $X_WL; do pre "$w"; "$(fn "$w")" || note "warmup_fail $w"; done
for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" off semi64 semi128); do
    for w in $X_WL; do
      pre "$w"
      timed_rss "$E" "$v" "${w//-/_}_ms" run_v "$v" "$(fn "$w")" || true
    done
  done
done
