#!/usr/bin/env bash
# Prototype of `pit garage prepull` (decisions 8a and 8b).
# Usage: k8-prepull.sh IMAGE...
#        k8-prepull.sh --compose FILE      (the images come from `docker compose config --images`)
#        k8-prepull.sh --wait
# The first two forms start the pulls in a separate process and return at
# once with exit 0. --wait waits for that process and prints one result line
# for each image. A failed pull does not fail the command. The log of each
# pull is in $PIT_RESULTS (default: ./pit-results).
# No docker program: the command refuses with exit 1.
set -euo pipefail
res="${PIT_RESULTS:-./pit-results}"
mkdir -p "$res"
if ! command -v docker >/dev/null; then echo "prepull refused: no docker program" >&2; exit 1; fi

if [ "${1:-}" = --wait ]; then
  if [ -f "$res/prepull.pid" ]; then
    pid=$(cat "$res/prepull.pid")
    while kill -0 "$pid" 2>/dev/null; do sleep 0.2; done
  fi
  [ -f "$res/prepull.status" ] && while read -r rc img; do
    if [ "$rc" = 0 ]; then echo "prepull ok: $img"; else echo "prepull failed (exit $rc): $img; the later start pulls it again"; fi
  done <"$res/prepull.status"
  exit 0
fi

images=()
if [ "${1:-}" = --compose ]; then
  mapfile -t images < <(docker compose -f "$2" config --images)
else
  images=("$@")
fi
rm -f "$res"/prepull.*.image "$res"/prepull.*.log
: >"$res/prepull.status"
i=0
for img in "${images[@]}"; do
  echo "$img" >"$res/prepull.$i.image"
  i=$((i + 1))
done
# One detached process starts all pulls and records the exit code of each.
export PIT_RES="$res"
# shellcheck disable=SC2016
setsid nohup bash -c '
  i=0
  pids=()
  for f in "$PIT_RES"/prepull.*.image; do
    img=$(cat "$f")
    ( docker pull -q "$img" >"$PIT_RES/prepull.$i.log" 2>&1; echo "$? $img" >>"$PIT_RES/prepull.status" ) &
    pids+=($!)
    i=$((i + 1))
  done
  wait "${pids[@]}" || true
' >/dev/null 2>&1 </dev/null &
echo $! >"$res/prepull.pid"
echo "prepull started: ${#images[@]} image(s)"
