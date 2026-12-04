#!/usr/bin/env bash
# x-seccomp-nosync, postgres workload.
# Variants: off, seccomp-nosync, tmpfs (data dir on tmpfs, for reference).
# Metrics: init_ms (pgbench -i -s 10), tps (pgbench 30 s), flushes and
# disk writes during the 30 s run.
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-seccomp-nosync-pg
PROFILE="$RUNNER_TEMP/nosync.json"

docker pull -q postgres:17 >/dev/null

pg_round() {
  local variant="$1" opts=()
  case "$variant" in
    off) ;;
    seccomp-nosync) opts=(--security-opt "seccomp=$PROFILE") ;;
    tmpfs) opts=(--tmpfs "/var/lib/postgresql/data:rw,size=2g") ;;
  esac
  docker rm -f x1pg >/dev/null 2>&1 || true
  docker run -d --name x1pg "${opts[@]}" -e POSTGRES_PASSWORD=pw \
    --shm-size=256m postgres:17 -c fsync=on -c synchronous_commit=on >/dev/null
  
  for _ in $(seq 1 120); do
    if docker exec x1pg pg_isready -U postgres -h 127.0.0.1 >/dev/null 2>&1; then break; fi
    sleep 0.5
  done
  # pg_isready can say yes during the init restart; wait for a real query.
  for _ in $(seq 1 120); do
    if docker exec x1pg psql -U postgres -h 127.0.0.1 -tAc 'select 1' >/dev/null 2>&1; then break; fi
    sleep 0.5
  done
  docker exec x1pg psql -U postgres -h 127.0.0.1 -tAc 'show fsync' | grep -qx on
  local t0 t1 d0 d1 out tps
  t0=$(now_ms)
  docker exec x1pg pgbench -U postgres -h 127.0.0.1 -i -s 10 -q postgres >/dev/null 2>&1
  t1=$(now_ms)
  emit "$EXP" "$variant" init_ms $((t1 - t0))
  read -r -a d0 <<<"$(disk_counts)"
  out=$(docker exec x1pg pgbench -U postgres -h 127.0.0.1 -c 4 -j 2 -T 30 postgres 2>&1)
  read -r -a d1 <<<"$(disk_counts)"
  tps=$(echo "$out" | awk '/^tps = / {print int($3); exit}')
  emit "$EXP" "$variant" tps "${tps:-0}"
  emit "$EXP" "$variant" run_flushes $((d1[1] - d0[1]))
  emit "$EXP" "$variant" run_disk_writes $((d1[0] - d0[0]))
  docker rm -f x1pg >/dev/null
}

for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off seccomp-nosync off tmpfs; do
    # off runs twice per round, so that each variant has an off neighbour.
    pg_round "$v"
  done
done
