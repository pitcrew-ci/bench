#!/usr/bin/env bash
# K3 x-ready-pg-race: the postgres preset (services form) with the new
# start options (60s, 200ms) and two health commands:
#   sock: pg_isready -U postgres                 (pit today, Unix socket)
#   tcp:  pg_isready -U postgres -h 127.0.0.1    (spec 3.3)
# After "healthy" (poll each 50 ms), the script runs one real query over TCP
# at once. A refused query means a false "healthy".
# Metrics: healthy_ms, refused (1 or 0), ready_ms, gap_ms (ready - healthy).
# Usage: k3-pg-race.sh  (K3_ROUNDS rounds, default 20)
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
# shellcheck source=experiments/docker/gates-presets.sh
source "$(dirname "$0")/gates-presets.sh"
preset_load postgres services
docker pull -q "$P_IMAGE" >/dev/null
note "k3 image=$(docker image inspect -f '{{index .RepoDigests 0}}' "$P_IMAGE")"

race_round() {
  local variant="$1" cmd t0 h r refused=1
  case "$variant" in
    sock) cmd='pg_isready -U postgres' ;;
    tcp) cmd='pg_isready -U postgres -h 127.0.0.1' ;;
  esac
  docker rm -f x2r >/dev/null 2>&1 || true
  t0=$(now_ms)
  docker run -d --name x2r "${P_OPTS[@]}" --health-cmd "$cmd" --health-interval 2s \
    --health-timeout 5s --health-retries 30 --health-start-period 60s \
    --health-start-interval 200ms "$P_IMAGE" "${P_ARGS[@]}" >/dev/null
  h=$(wait_healthy x2r "$t0" 120000) || true
  if docker exec x2r sh -c "$P_READY" >/dev/null 2>&1; then refused=0; fi
  r=$(wait_ready x2r "$t0" 120000) || true
  emit k3-pg-race "$variant" healthy_ms "$h"
  emit k3-pg-race "$variant" refused "$refused"
  emit k3-pg-race "$variant" ready_ms "$r"
  emit k3-pg-race "$variant" gap_ms $((r - h))
  docker rm -f x2r >/dev/null
}

for _ in $(seq 1 "${K3_ROUNDS:-20}"); do
  for v in sock tcp; do race_round "$v"; done
done
