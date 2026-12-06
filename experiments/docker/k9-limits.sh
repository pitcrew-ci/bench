#!/usr/bin/env bash
# K9 x-seccomp-limits: which durability methods pass the no-sync filter.
# golimits writes K9_BLOCKS blocks of 4 KiB with one method (see golimits/).
#   container: off (Docker default profile) and nosync (the nosync profile),
#              in the container file system (overlay2)
#   host:      off and wrapper (nosync-wrap.py, python3-seccomp), on the
#              runner disk ($RUNNER_TEMP)
# Metrics per method: ms (-1 when the method fails; the error is a note)
# and the disk writes during the run.
# Usage: k9-limits.sh
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
PROFILE="$RUNNER_TEMP/nosync.json"
BIN="$RUNNER_TEMP/golimits"
N="${K9_BLOCKS:-1000}"
MODES=(buffered fsync fdatasync sync_file_range syncfs msync osync odsync rwf_sync rwf_dsync odirect iouring_fsync)

(cd "$X_DIR/golimits" && CGO_ENABLED=0 go build -o "$BIN" .)
note "k9 blocks=$N io_uring_disabled=$(cat /proc/sys/kernel/io_uring_disabled 2>/dev/null || echo none)"
note "k9 profile_io_uring_rules=$(jq -c '[.syscalls[] | select(.names | map(startswith("io_uring")) | any) | {names, action}]' "$PROFILE")"

record() {
  # record WHERE VARIANT MODE COMMAND...
  local where="$1" variant="$2" mode="$3" d0 d1 out ms
  shift 3
  read -r -a d0 <<<"$(disk_counts)"
  out=$("$@" "$mode" "$N" "${K9_WORK:-/work}" 2>&1 || true)
  read -r -a d1 <<<"$(disk_counts)"
  ms=$(echo "$out" | sed -n 's/^ms=\(-\{0,1\}[0-9]*\).*/\1/p' | head -1)
  emit "k9-$where-$mode" "$variant" ms "${ms:--1}"
  emit "k9-$where-$mode" "$variant" disk_writes $((d1[0] - d0[0]))
  case "$out" in *err=*) note "k9 $where $variant $mode $out" ;; esac
}

start_box() {
  local name="$1" opts=()
  [ "$name" = x2k9nosync ] && opts=(--security-opt "seccomp=$PROFILE")
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker run -d --name "$name" "${opts[@]}" -v "$BIN:/golimits:ro" alpine:3.25 sleep infinity >/dev/null
  docker exec "$name" mkdir -p /work
}
start_box x2k9off
start_box x2k9nosync
mkdir -p "$RUNNER_TEMP/k9"

for _ in $(seq 1 "$X_ROUNDS"); do
  for m in "${MODES[@]}"; do
    record container off "$m" docker exec x2k9off /golimits
    record container nosync "$m" docker exec x2k9nosync /golimits
    K9_WORK="$RUNNER_TEMP/k9" record host off "$m" "$BIN"
    K9_WORK="$RUNNER_TEMP/k9" record host wrapper "$m" python3 "$X_DIR/nosync-wrap.py" "$BIN"
  done
done
docker rm -f x2k9off x2k9nosync >/dev/null
