#!/usr/bin/env bash
# x-dataroot-tmpfs: the Docker data-root on disk (off) or on a 6 GiB tmpfs.
# Metrics per round, from an empty data-root:
#   pull_ms:     pull of postgres:17, node:22, redis:7, mongo:8 (one after another)
#   healthy_ms:  docker run of postgres:17 to the health status "healthy"
#   build_ms:    docker build --no-cache of a small apt-get install Dockerfile
#   tmpfs_used_mb, mem_avail_mb: RAM headroom after the round
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-dataroot-tmpfs
IMAGES=(postgres:17 node:22 redis:7 mongo:8)

round() {
  local variant="$1" t0 t1 h
  if [ "$variant" = tmpfs ]; then dataroot_tmpfs_on; else dataroot_tmpfs_off; docker_empty; fi
  t0=$(now_ms)
  for img in "${IMAGES[@]}"; do docker pull -q "$img" >/dev/null; done
  t1=$(now_ms)
  emit "$EXP" "$variant" pull_ms $((t1 - t0))

  t0=$(now_ms)
  docker run -d --name x1pg -e POSTGRES_PASSWORD=pw \
    --health-cmd 'pg_isready -U postgres -h 127.0.0.1' \
    --health-interval 1s --health-start-period 30s --health-start-interval 100ms \
    postgres:17 >/dev/null
  h=$(wait_healthy x1pg "$t0")
  emit "$EXP" "$variant" healthy_ms "$h"
  docker rm -f x1pg >/dev/null

  docker pull -q ubuntu:24.04 >/dev/null
  t0=$(now_ms)
  docker build -q --no-cache -t x1-small -f "$X_DIR/Dockerfile.small" "$X_DIR" >/dev/null
  t1=$(now_ms)
  emit "$EXP" "$variant" build_ms $((t1 - t0))

  if [ "$variant" = tmpfs ]; then
    emit "$EXP" "$variant" tmpfs_used_mb "$(df -BM --output=used "$TMPFS_ROOT" | tail -1 | tr -d ' M')"
  fi
  emit "$EXP" "$variant" mem_avail_mb "$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)"
  docker_empty
}

for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off tmpfs; do round "$v"; done
done
dataroot_tmpfs_off
