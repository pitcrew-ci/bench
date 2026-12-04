#!/usr/bin/env bash
# x-writeback: higher dirty-page limits and a longer ext4 journal commit
# interval, so that a job that writes GBs does not wait for the disk.
# Workloads (all on the root file system, in RUNNER_TEMP):
#   restore_ms: tar -I zstd -xf of a cache archive (the Go module cache and
#               the Go build cache after a build of hugo), as a cache restore
#   build_ms:   cargo build (debug) of ripgrep with a new target folder
# Before each run: the outputs of the last run are removed and sync runs.
#   off:   the runner default
#   dirty: vm.dirty_background_ratio=50 vm.dirty_ratio=80
#          vm.dirty_expire_centisecs=60000 vm.dirty_writeback_centisecs=6000
#   mount: dirty + remount / with noatime,commit=600,nobarrier
# The runner default of / can already have nobarrier and a long commit
# interval; the facts line root_opts records it.
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-writeback
SYSCTLS="vm.dirty_background_ratio vm.dirty_ratio vm.dirty_expire_centisecs vm.dirty_writeback_centisecs"
ORIG_OPTS=$(findmnt -no OPTIONS /)
# A remount keeps an option that it does not name, so name barrier and
# commit when the runner default does not name them.
RESET_OPTS="$ORIG_OPTS"
case "$ORIG_OPTS" in *barrier*) ;; *) RESET_OPTS="$RESET_OPTS,barrier" ;; esac
case "$ORIG_OPTS" in *commit=*) ;; *) RESET_OPTS="$RESET_OPTS,commit=5" ;; esac
# shellcheck disable=SC2086
note "facts sysctl=$(sysctl -n $SYSCTLS | tr '\n' ',') root_opts=$ORIG_OPTS"
for q in /sys/block/*/queue/scheduler; do
  d=$(echo "$q" | cut -d/ -f4)
  case "$d" in loop*|ram*|zram*) continue ;; esac
  note "facts blk $d scheduler=$(tr ' ' '_' <"$q") read_ahead_kb=$(cat "/sys/block/$d/queue/read_ahead_kb")"
done
declare -A DEF
for k in $SYSCTLS; do DEF[$k]=$(sysctl -n "$k"); done

# The cache archive: the Go module cache and the Go build cache after a
# build of hugo, as actions/setup-go saves and restores them.
HUGO="$G_WORK/hugo"
fetch_src "$HUGO_REPO" "$HUGO_SHA" "$HUGO"
mkdir -p "$G_WORK/c-src"
(cd "$HUGO" && GOMODCACHE="$G_WORK/c-src/mod" GOCACHE="$G_WORK/c-src/build" GOTOOLCHAIN=local GOFLAGS=-mod=mod go build -o /dev/null .)
tar -C "$G_WORK" -I 'zstd -T0 -3' -cf "$G_WORK/cache.tar.zst" c-src
note "workload cache_src_mb=$(du -sm "$G_WORK/c-src" | cut -f1)"
chmod -R u+w "$G_WORK/c-src" && rm -rf "$G_WORK/c-src"
note "workload archive_mb=$(($(stat -c %s "$G_WORK/cache.tar.zst") / 1048576)) files=$(tar -I zstd -tf "$G_WORK/cache.tar.zst" | wc -l)"

RG="$G_WORK/rg"
fetch_src "$RG_REPO" "$RG_SHA" "$RG"
(cd "$RG" && cargo fetch --locked -q)
note "workload $RG_REPO@$RG_SHA cargo build (debug)"

set_variant() {
  local k
  case "$1" in
    off)
      for k in $SYSCTLS; do sudo sysctl -qw "$k=${DEF[$k]}"; done
      sudo mount -o "remount,$RESET_OPTS" / ;;
    dirty|mount)
      sudo sysctl -qw vm.dirty_background_ratio=50 vm.dirty_ratio=80 \
        vm.dirty_expire_centisecs=60000 vm.dirty_writeback_centisecs=6000
      if [ "$1" = mount ]; then
        sudo mount -o remount,noatime,commit=600,nobarrier /
      else
        sudo mount -o "remount,$RESET_OPTS" /
      fi ;;
  esac
}

one_run() {
  local v="$1" rec="$2" before after w0 f0 w1 f1 t1 t2
  chmod -R u+w "$G_WORK/restore" 2>/dev/null || true
  rm -rf "$G_WORK/restore" "$RG/target"
  sync
  set_variant "$v"
  mkdir -p "$G_WORK/restore"
  read -r w0 f0 < <(disk_counts)
  before=$(awk '/^pgpgout/ {print $2}' /proc/vmstat)
  t1=$(ms tar -C "$G_WORK/restore" -I zstd -xf "$G_WORK/cache.tar.zst")
  t2=$(ms bash -c "cd '$RG' && cargo build --locked --offline -q")
  read -r w1 f1 < <(disk_counts)
  after=$(awk '/^pgpgout/ {print $2}' /proc/vmstat)
  [ "$rec" = 1 ] || return 0
  emit "$EXP" "$v" restore_ms "$t1"
  emit "$EXP" "$v" build_ms "$t2"
  emit "$EXP" "$v" total_ms $((t1 + t2))
  emit "$EXP" "$v" disk_writes $((w1 - w0))
  emit "$EXP" "$v" disk_flushes $((f1 - f0))
  emit "$EXP" "$v" pgpgout_mb $(((after - before) / 1024))
  emit "$EXP" "$v" dirty_end_mb "$(awk '/^Dirty:/ {print int($2/1024)}' /proc/meminfo)"
}

# Round 0 warms the page cache of the archive and the cargo registry.
one_run off 0
for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off dirty mount; do one_run "$v" 1; done
done
set_variant mount
note "verify mount opts=$(findmnt -no OPTIONS /) dirty_ratio=$(sysctl -n vm.dirty_ratio)"
set_variant off
