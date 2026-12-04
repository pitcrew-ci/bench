#!/usr/bin/env bash
# x-zram-swappiness: swap to compressed RAM (zram) or a low swappiness,
# for a job under memory pressure.
# Memory pressure: memhold.py holds (MemAvailable - X_HOLD_FREE_MB) of
# anonymous memory, as large service containers do, and reads 5 % of it
# each second. This part is synthetic; the build is real. With 500 MB
# free, the build needs swap; without swap the OOM killer stops the holder.
# Workload: cold go build ./cmd/gh of cli/cli v2.106.1 (empty GOCACHE).
#   off:   the runner default swap devices, vm.swappiness at the default
#   swap1: the runner default swap devices, vm.swappiness=1
#   zram:  no swap file; an 8 GiB zram device (lz4), vm.swappiness=80,
#          vm.page-cluster=0
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-zram-swappiness
HOLD_FREE_MB="${X_HOLD_FREE_MB:-500}"
export GOMODCACHE="$G_WORK/modcache" GOCACHE="$G_WORK/gocache" GOTOOLCHAIN=local

DEF_SWAPPINESS=$(sysctl -n vm.swappiness)
DEF_CLUSTER=$(sysctl -n vm.page-cluster)
# The runner default swap devices (a file, a zram device or none).
DEF_SWAPS=$(swapon --noheadings --show=NAME | tr '\n' ' ')
note "facts swappiness=$DEF_SWAPPINESS page_cluster=$DEF_CLUSTER default_swaps=${DEF_SWAPS:-none}"

CLI="$G_WORK/cli"
fetch_src "$CLI_REPO" "$CLI_SHA" "$CLI"
(cd "$CLI" && go mod download)
note "workload $CLI_REPO@$CLI_SHA go build ./cmd/gh cold under a memory holder"

ZRAM=""
VARIANTS="off swap1"
if sudo modprobe zram 2>/dev/null; then
  ZRAM=$(sudo zramctl --find --size 8G --algorithm lz4 2>/dev/null || true)
  if [ -n "$ZRAM" ]; then
    sudo mkswap -q "$ZRAM" >/dev/null
    VARIANTS="off swap1 zram"
  fi
fi
note "facts zram_device=${ZRAM:-unavailable}"

set_variant() {
  sudo swapoff -a
  case "$1" in
    off|swap1)
      for s in $DEF_SWAPS; do sudo swapon "$s"; done
      sudo sysctl -qw vm.page-cluster="$DEF_CLUSTER"
      if [ "$1" = off ]; then sudo sysctl -qw vm.swappiness="$DEF_SWAPPINESS"; else sudo sysctl -qw vm.swappiness=1; fi ;;
    zram)
      sudo swapon -p 100 "$ZRAM"
      sudo sysctl -qw vm.swappiness=80 vm.page-cluster=0 ;;
  esac
}

vm() { awk -v k="$1" '$1 == k {print $2}' /proc/vmstat; }
psi_full() { awk '/^full/ {sub("total=", "", $5); print $5}' /proc/pressure/memory 2>/dev/null || echo 0; }

one_round() {
  local v="$1" rec="$2" hold pid t si so mf ps rc=0 t0
  set_variant "$v"
  (cd "$CLI" && go clean -cache)
  sync; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null
  hold=$(( $(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo) - HOLD_FREE_MB ))
  rm -f "$G_WORK/ready"
  python3 "$G_DIR/memhold.py" "$hold" "$G_WORK/ready" &
  pid=$!
  for _ in $(seq 1 240); do [ -f "$G_WORK/ready" ] && break; sleep 0.5; done
  si=$(vm pswpin); so=$(vm pswpout); mf=$(vm pgmajfault); ps=$(psi_full)
  t0=$(now_ms)
  (cd "$CLI" && go build -o gh ./cmd/gh) >"$G_WORK/b.log" 2>&1 || rc=$?
  t=$(($(now_ms) - t0))
  if [ "$rec" != 1 ]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; return 0; fi
  emit "$EXP" "$v" build_ms "$t"
  emit "$EXP" "$v" build_rc "$rc"
  emit "$EXP" "$v" hold_mb "$hold"
  # 0 when the OOM killer stopped the holder (no swap, or too little).
  emit "$EXP" "$v" holder_alive "$(kill -0 "$pid" 2>/dev/null && echo 1 || echo 0)"
  emit "$EXP" "$v" pswpin $(($(vm pswpin) - si))
  emit "$EXP" "$v" pswpout $(($(vm pswpout) - so))
  emit "$EXP" "$v" pgmajfault $(($(vm pgmajfault) - mf))
  emit "$EXP" "$v" psi_full_ms $((($(psi_full) - ps) / 1000))
  if [ "$v" = zram ]; then
    emit "$EXP" "$v" zram_data_mb "$(sudo zramctl --raw --noheadings --bytes --output DATA "$ZRAM" | awk '{print int($1/1048576)}')"
    emit "$EXP" "$v" zram_compr_mb "$(sudo zramctl --raw --noheadings --bytes --output TOTAL "$ZRAM" | awk '{print int($1/1048576)}')"
  fi
  kill "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true
}

# Round 0 warms the page cache and is not recorded.
one_round off 0
for _ in $(seq 1 "$X_ROUNDS"); do
  for v in $VARIANTS; do one_round "$v" 1; done
done
note "verify swaps_after=$(swapon --noheadings --show=NAME,PRIO | tr ' \n' '_,')"
set_variant off
