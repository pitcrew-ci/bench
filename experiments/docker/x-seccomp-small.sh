#!/usr/bin/env bash
# x-seccomp-nosync, small workloads:
#   go:     a static Go program, 2,000 x (write 4 KiB + fsync), in a container
#   sqlite: sqlite3 on alpine (musl), 1,000 inserts, one transaction each
#   host:   `go test` of a package that fsyncs, with and with no seccomp wrapper
# Variants: off, seccomp-nosync (container) and off, wrapper (host).
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
PROFILE="$RUNNER_TEMP/nosync.json"

docker build -q -t x1-sqlite -f "$X_DIR/Dockerfile.sqlite" "$X_DIR" >/dev/null
sql="$RUNNER_TEMP/inserts.sql"
{
  echo 'create table t(id integer primary key, v text);'
  for i in $(seq 1 1000); do echo "insert into t(v) values('row $i');"; done
} >"$sql"

start_box() {
  local variant="$1" opts=()
  [ "$variant" = seccomp-nosync ] && opts=(--security-opt "seccomp=$PROFILE")
  docker rm -f x1box >/dev/null 2>&1 || true
  docker run -d --name x1box "${opts[@]}" \
    -v "$RUNNER_TEMP/gofsync:/gofsync:ro" -v "$sql:/inserts.sql:ro" \
    x1-sqlite sleep infinity >/dev/null
  docker exec x1box mkdir -p /work
}

box_round() {
  local variant="$1" d0 d1 out t0 t1
  start_box "$variant"
  read -r -a d0 <<<"$(disk_counts)"
  out=$(docker exec x1box /gofsync work 2000 /work)
  read -r -a d1 <<<"$(disk_counts)"
  emit x-seccomp-nosync-go "$variant" ms "${out#ms=}"
  emit x-seccomp-nosync-go "$variant" flushes $((d1[1] - d0[1]))
  emit x-seccomp-nosync-go "$variant" disk_writes $((d1[0] - d0[0]))
  read -r -a d0 <<<"$(disk_counts)"
  t0=$(now_ms)
  docker exec x1box sh -c 'rm -f /work/db && sqlite3 /work/db < /inserts.sql'
  t1=$(now_ms)
  read -r -a d1 <<<"$(disk_counts)"
  emit x-seccomp-nosync-sqlite "$variant" ms $((t1 - t0))
  emit x-seccomp-nosync-sqlite "$variant" flushes $((d1[1] - d0[1]))
  emit x-seccomp-nosync-sqlite "$variant" disk_writes $((d1[0] - d0[0]))
  [ "$(docker exec x1box sqlite3 /work/db 'select count(*) from t')" = 1000 ]
  docker rm -f x1box >/dev/null
}

for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off seccomp-nosync; do box_round "$v"; done
done

# Host process: a seccomp wrapper around `go test`. X_SKIP_HOST=1 skips it
# (X2 check K8 runs the container part only).
[ "${X_SKIP_HOST:-0}" = 1 ] && exit 0
cd "$X_DIR/fsyncpkg"
go test -count=1 . >/dev/null   # fill the build cache first
python3 "$X_DIR/nosync-wrap.py" "$RUNNER_TEMP/gofsync" probe | sed 's/^/note host-wrapper probe /' | tee -a "$X_OUT"
host_round() {
  local variant="$1" d0 d1 t0 t1 cmd=(go test -count=1 .)
  [ "$variant" = wrapper ] && cmd=(python3 "$X_DIR/nosync-wrap.py" "${cmd[@]}")
  read -r -a d0 <<<"$(disk_counts)"
  t0=$(now_ms)
  "${cmd[@]}" >/dev/null
  t1=$(now_ms)
  read -r -a d1 <<<"$(disk_counts)"
  emit x-seccomp-nosync-host "$variant" ms $((t1 - t0))
  emit x-seccomp-nosync-host "$variant" flushes $((d1[1] - d0[1]))
  emit x-seccomp-nosync-host "$variant" disk_writes $((d1[0] - d0[0]))
}
for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off wrapper; do host_round "$v"; done
done
