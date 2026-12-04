#!/usr/bin/env bash
# K2 x-ready-presets: time to "healthy" and the number of health probes for
# each preset, with the exact pit health commands.
#   present: the services options of pit today (interval 2s, no start-interval)
#   new:     the values of the spec, 3.2 and 3.3
# Metrics per container:
#   healthy_ms  docker run to the status "healthy" (poll each 50 ms)
#   probes      health probes until "healthy" (exec_die events)
#   ready_ok    1 when one real query works at once after "healthy", else 0
#   ready_ms    docker run to the first real query that works
# With K2_FAIL=1 the job also times a failed start (a health command that
# always fails) with the present and the new postgres options.
# Usage: k2-ready-presets.sh PRESET...
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
# shellcheck source=experiments/docker/gates-presets.sh
source "$(dirname "$0")/gates-presets.sh"

for p in "$@"; do
  preset_load "$p" services
  docker pull -q "$P_IMAGE" >/dev/null
  note "k2 image $p=$(docker image inspect -f '{{index .RepoDigests 0}}' "$P_IMAGE")"
done
note "k2 api_version=$(docker version --format '{{.Server.APIVersion}}')"

ready_round() {
  local p="$1" variant="$2" t0 h r ok n th
  preset_load "$p" services
  if [ "$variant" = present ]; then health_present; else health_new; fi
  docker rm -f x2h >/dev/null 2>&1 || true
  t0=$(now_ms)
  docker run -d --name x2h "${P_OPTS[@]}" "${HOPTS[@]}" "$P_IMAGE" "${P_ARGS[@]}" >/dev/null
  h=$(wait_healthy x2h "$t0" 300000) || true
  th=$(date +%s.%N)
  ok=0
  if [ "$h" != -1 ] && docker exec x2h sh -c "$P_READY" >/dev/null 2>&1; then ok=1; fi
  r=$(wait_ready x2h "$t0" 300000) || true
  n=$(docker events --since "$(awk -v t="$t0" 'BEGIN{printf "%.3f", t/1000}')" --until "$th" \
    --filter container=x2h --filter event=exec_die --format x | wc -l)
  emit "k2-$p" "$variant" healthy_ms "$h"
  emit "k2-$p" "$variant" probes "$n"
  emit "k2-$p" "$variant" ready_ok "$ok"
  emit "k2-$p" "$variant" ready_ms "$r"
  docker rm -f x2h >/dev/null
}

for _ in $(seq 1 "$X_ROUNDS"); do
  for p in "$@"; do
    for v in present new; do ready_round "$p" "$v"; done
  done
done

if [ "${K2_FAIL:-0}" = 1 ]; then
  # A failed start: the health command always fails. Time to "unhealthy".
  preset_load postgres services
  for v in present new; do
    if [ "$v" = present ]; then health_present; else health_new; fi
    HOPTS[1]=false
    docker rm -f x2f >/dev/null 2>&1 || true
    t0=$(now_ms)
    docker run -d --name x2f "${P_OPTS[@]}" "${HOPTS[@]}" "$P_IMAGE" "${P_ARGS[@]}" >/dev/null
    while :; do
      s=$(docker inspect -f '{{.State.Health.Status}}' x2f)
      [ "$s" = unhealthy ] && break
      [ $(($(now_ms) - t0)) -gt 400000 ] && break
      sleep 0.2
    done
    emit k2-failed-start "$v" unhealthy_ms $(($(now_ms) - t0))
    docker rm -f x2f >/dev/null
  done
fi
