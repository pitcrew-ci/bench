#!/usr/bin/env bash
# x-pull: pull time of 4 images from an empty cache, off vs one variant.
# Usage: x-pull.sh <variant>
#   mcd10       daemon.json max-concurrent-downloads=10
#   containerd  the containerd image store (the opposite of the runner default)
#   pigz        unpigz on PATH and allowed; off hides it (MOBY_DISABLE_PIGZ)
#   mirror      registry-mirrors https://mirror.gcr.io
# Before each pull: docker system prune -af, then a docker restart.
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
X="$1"
EXP="x-pull-$X"
IMAGES=(postgres:17 node:22 mongo:8 opensearchproject/opensearch:2)
NOPIGZ=$'Environment=MOBY_DISABLE_PIGZ=true\nEnvironment=CONTAINERD_DISABLE_PIGZ=1'

default_cd=$(docker info --format '{{.Driver}}' | grep -qx overlayfs && echo true || echo false)
note "$EXP default_containerd_store=$default_cd"
if [ "$X" = pigz ]; then
  command -v unpigz >/dev/null || sudo apt-get install -y -qq pigz >/dev/null
  note "$EXP unpigz=$(command -v unpigz) version=$(unpigz -V 2>&1 | head -1 | tr ' ' '_')"
fi

configure() {
  local variant="$1"
  case "$variant:$X" in
    off:pigz) docker_config '{}' "$NOPIGZ" ;;
    off:*) docker_config '{}' ;;
    x:mcd10) docker_config '{"max-concurrent-downloads": 10}' ;;
    x:containerd)
      if [ "$default_cd" = true ]; then
        docker_config '{"features": {"containerd-snapshotter": false}}'
      else
        docker_config '{"features": {"containerd-snapshotter": true}}'
      fi ;;
    x:pigz) docker_config '{}' ;;
    x:mirror) docker_config '{"registry-mirrors": ["https://mirror.gcr.io"]}' ;;
  esac
}

# Count unpigz processes during a pull. This shows if Docker uses unpigz.
watch_pigz() {
  local seen=0
  while [ -e "$RUNNER_TEMP/x1-pulling" ]; do
    if pgrep -x unpigz >/dev/null 2>&1; then seen=1; fi
    sleep 0.1
  done
  echo "$seen" >"$RUNNER_TEMP/x1-pigz-seen"
}

round() {
  local variant="$1" name t1 ti total=0 seen
  name=$([ "$variant" = off ] && echo off || echo "$X")
  configure "$variant"
  docker_empty
  sudo systemctl restart docker
  docker_wait
  [ -z "$(docker images -q)" ] || { echo "image cache is not empty" >&2; exit 1; }
  touch "$RUNNER_TEMP/x1-pulling"
  watch_pigz &
  for img in "${IMAGES[@]}"; do
    ti=$(now_ms)
    docker pull -q "$img" >/dev/null
    t1=$(now_ms)
    emit "$EXP" "$name" "ms_${img//[\/:]/_}" $((t1 - ti))
    total=$((total + t1 - ti))
  done
  rm -f "$RUNNER_TEMP/x1-pulling"
  wait
  seen=$(cat "$RUNNER_TEMP/x1-pigz-seen")
  emit "$EXP" "$name" total_ms "$total"
  emit "$EXP" "$name" unpigz_seen "$seen"
  emit "$EXP" "$name" driver_overlayfs "$(docker info --format '{{.Driver}}' | grep -qx overlayfs && echo 1 || echo 0)"
  docker_empty
}

for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off x; do round "$v"; done
done
docker_config '{}'
