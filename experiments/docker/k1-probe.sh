#!/usr/bin/env bash
# K1 x-ready-services: the first step of a job with one services: entry.
# The runner started the service and waited for "healthy" in the step
# "Initialize containers". k1-collect.py reads the times of that step from
# the job log. This step records what the job log does not hold:
#   step_gap_ms     service start (State.StartedAt) to this step
#   healthy_ms      service start to the end of the first good probe
#                   (-1 when the health log no longer holds it)
#   first_query_ok  1 when one real query works at once, else 0
# Env: CID (service container id), PRESET, VARIANT, LABEL.
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
# shellcheck source=experiments/docker/gates-presets.sh
source "$(dirname "$0")/gates-presets.sh"
t_step=$(date +%s%N)
preset_load "$PRESET" services
ok=0
if docker exec "$CID" sh -c "$P_READY" >/dev/null 2>&1; then ok=1; fi
read -r gap healthy < <(docker inspect "$CID" | python3 -c '
import json, sys
from datetime import datetime
def ns(s):
    # 2026-12-04T03:20:05.123456789Z: keep microseconds for fromisoformat.
    head, _, frac = s.rstrip("Z").partition(".")
    frac = (frac + "000000")[:6]
    return int(datetime.fromisoformat(head + "." + frac + "+00:00").timestamp() * 1e9)
c = json.load(sys.stdin)[0]
start = ns(c["State"]["StartedAt"])
log = (c["State"].get("Health") or {}).get("Log") or []
first_ok = next((i for i, e in enumerate(log) if e["ExitCode"] == 0), None)
healthy = -1
if first_ok is not None and (first_ok > 0 or len(log) < 5):
    healthy = (ns(log[first_ok]["End"]) - start) // 1000000
print((int(sys.argv[1]) - start) // 1000000, healthy)
' "$t_step")
note "k1 label=$LABEL preset=$PRESET variant=$VARIANT docker=$(docker version --format '{{.Server.Version}}') api=$(docker version --format '{{.Server.APIVersion}}') kernel=$(uname -r)"
note "k1 image=$(docker inspect -f '{{.Config.Image}}' "$CID")"
emit "k1-$PRESET-$LABEL" "$VARIANT" step_gap_ms "$gap"
emit "k1-$PRESET-$LABEL" "$VARIANT" healthy_ms "$healthy"
emit "k1-$PRESET-$LABEL" "$VARIANT" first_query_ok "$ok"
