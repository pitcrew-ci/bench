#!/usr/bin/env bash
# x-ready, part 1: time from `docker run` to "healthy" for postgres:17 and redis:8.
#   off:        --health-cmd only (Docker default interval 30 s)
#   int1s:      --health-interval 1s
#   start200ms: --health-start-period 60s --health-start-interval 200ms
# x-ready, part 2: `docker run -d` of a container with 20 published ports,
#   userland-proxy on (off variant, the default) vs "userland-proxy": false.
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
docker pull -q postgres:17 >/dev/null
docker pull -q redis:8 >/dev/null
api=$(docker version --format '{{.Server.APIVersion}}')
note "x-ready api_version=$api (start-interval needs 1.44)"

health_round() {
  local image="$1" variant="$2" cmd opts=() t0 h
  case "$image" in
    postgres:17) cmd='pg_isready -U postgres -h 127.0.0.1' ;;
    redis:8) cmd='redis-cli ping | grep -q PONG' ;;
  esac
  case "$variant" in
    off) ;;
    int1s) opts=(--health-interval 1s) ;;
    start200ms) opts=(--health-start-period 60s --health-start-interval 200ms) ;;
  esac
  docker rm -f x1h >/dev/null 2>&1 || true
  t0=$(now_ms)
  docker run -d --name x1h -e POSTGRES_PASSWORD=pw --health-cmd "$cmd" "${opts[@]}" "$image" >/dev/null
  h=$(wait_healthy x1h "$t0" 120000) || true
  emit "x-ready-${image%%:*}" "$variant" healthy_ms "$h"
  docker rm -f x1h >/dev/null
}

for _ in $(seq 1 "$X_ROUNDS"); do
  for img in postgres:17 redis:8; do
    for v in off int1s start200ms; do health_round "$img" "$v"; done
  done
done

ports=()
for p in $(seq 1 20); do ports+=(-p "$((30000 + p)):$((10000 + p))"); done
proxy_round() {
  local variant="$1" t0 t1 n
  docker rm -f x1p >/dev/null 2>&1 || true
  t0=$(now_ms)
  docker run -d --name x1p "${ports[@]}" redis:8 >/dev/null
  t1=$(now_ms)
  n=$(pgrep -c -x docker-proxy || true)
  emit x-ready-ports "$variant" run_ms $((t1 - t0))
  emit x-ready-ports "$variant" docker_proxy_procs "${n:-0}"
  t0=$(now_ms)
  docker rm -f x1p >/dev/null
  t1=$(now_ms)
  emit x-ready-ports "$variant" rm_ms $((t1 - t0))
}
for _ in $(seq 1 "$X_ROUNDS"); do
  docker_config '{}'
  proxy_round off
  docker_config '{"userland-proxy": false}'
  proxy_round noproxy
done
docker_config '{}'
