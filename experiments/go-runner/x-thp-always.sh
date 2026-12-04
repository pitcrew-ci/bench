#!/usr/bin/env bash
# x-thp-always: transparent huge pages "always" for build tools.
# Workloads:
#   go_ms:    cold go build ./cmd/gh of cli/cli v2.106.1 (empty GOCACHE)
#   cargo_ms: cargo build (debug) of ripgrep with a new target folder
#   off:    the runner default (recorded in the facts)
#   always: enabled=always, defrag unchanged
#   defer:  enabled=always, defrag=defer+madvise
# Checks: the peak of AnonHugePages during the run, and the deltas of
# thp_fault_alloc and compact_stall in /proc/vmstat.
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-thp-always
T=/sys/kernel/mm/transparent_hugepage
DEF_EN=$(grep -o '\[[a-z+]*\]' $T/enabled | tr -d '[]')
DEF_DF=$(grep -o '\[[a-z+]*\]' $T/defrag | tr -d '[]')
note "facts thp_enabled=$DEF_EN thp_defrag=$DEF_DF"
export GOMODCACHE="$G_WORK/modcache" GOCACHE="$G_WORK/gocache" GOTOOLCHAIN=local

CLI="$G_WORK/cli"
fetch_src "$CLI_REPO" "$CLI_SHA" "$CLI"
(cd "$CLI" && go mod download)
RG="$G_WORK/rg"
fetch_src "$RG_REPO" "$RG_SHA" "$RG"
(cd "$RG" && cargo fetch --locked -q)
note "workload $CLI_REPO@$CLI_SHA go build ./cmd/gh cold; $RG_REPO@$RG_SHA cargo build debug"

set_variant() {
  case "$1" in
    off) echo "$DEF_EN" | sudo tee $T/enabled >/dev/null; echo "$DEF_DF" | sudo tee $T/defrag >/dev/null ;;
    always) echo always | sudo tee $T/enabled >/dev/null; echo "$DEF_DF" | sudo tee $T/defrag >/dev/null ;;
    defer) echo always | sudo tee $T/enabled >/dev/null; echo defer+madvise | sudo tee $T/defrag >/dev/null ;;
  esac
}

vm() { awk -v k="$1" '$1 == k {print $2}' /proc/vmstat; }

# timed <variant> <metric> <command ...>
timed() {
  local v="$1" m="$2" t peak=0 a f0 c0 pid sampler="$G_WORK/ahp"
  shift 2
  f0=$(vm thp_fault_alloc); c0=$(vm compact_stall)
  : >"$sampler"
  ( while :; do awk '/AnonHugePages/ {print $2}' /proc/meminfo >>"$sampler"; sleep 0.5; done ) &
  pid=$!
  t=$(ms "$@")
  kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true
  [ "$REC" = 1 ] || return 0
  while read -r a; do if [ "${a:-0}" -gt "$peak" ]; then peak=$a; fi; done <"$sampler"
  emit "$EXP" "$v" "$m" "$t"
  emit "$EXP" "$v" "${m%_ms}_anonhuge_peak_mb" $((peak / 1024))
  emit "$EXP" "$v" "${m%_ms}_thp_fault_alloc" $(($(vm thp_fault_alloc) - f0))
  emit "$EXP" "$v" "${m%_ms}_compact_stall" $(($(vm compact_stall) - c0))
}

one_round() {
  local v="$1"
  set_variant "$v"
  (cd "$CLI" && go clean -cache)
  rm -rf "$RG/target"
  sync
  timed "$v" go_ms bash -c "cd '$CLI' && go build -o gh ./cmd/gh"
  timed "$v" cargo_ms bash -c "cd '$RG' && cargo build --locked --offline -q"
}

# Round 0 warms the page cache and is not recorded.
REC=0
for v in off always defer; do one_round "$v"; done
REC=1
for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off always defer; do one_round "$v"; done
done
set_variant always
note "verify enabled=$(tr ' ' '_' <$T/enabled) defrag=$(tr ' ' '_' <$T/defrag)"
set_variant off
