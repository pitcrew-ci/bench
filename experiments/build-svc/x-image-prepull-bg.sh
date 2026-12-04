#!/usr/bin/env bash
# x-image-prepull-bg: pull the images of a compose stack in the background while the job installs.
# Usage: x-image-prepull-bg.sh <stack>
#   stack pg-redis: postgres 17 + redis 8; the install step is "npm ci" of nestjs/nest (warm npm cache)
#   stack mysql-es: mysql 8.4 + elasticsearch 8; the install step is "pip install" of the
#                   Superset requirements into a new venv (warm pip cache)
# Variants: off      the install, then "docker compose up -d --wait" (pulls the images)
#           prepull  "docker compose pull -q" in the background, the install, then the same "up"
# Before each measurement: no stack images in the store, no node_modules or venv.
# Metric: ms from the start to a healthy stack; also the ms of the install alone.
# A "nice" variant is not measured: the pull runs in dockerd, and nice on the client has no effect.
set -euo pipefail
# shellcheck source=experiments/build-svc/lib.sh
source "$(dirname "$0")/lib.sh"
STACK="$1"
E="x-image-prepull-bg-$STACK"
X_PG_IMAGE=$(lock_image postgres)
X_REDIS_IMAGE=$(lock_image redis)
X_MYSQL_IMAGE=$(lock_image mysql)
X_ES_IMAGE=$(lock_image elasticsearch)
export X_PG_IMAGE X_REDIS_IMAGE X_MYSQL_IMAGE X_ES_IMAGE
CF=(-p x3c -f "$B_DIR/compose/$STACK.yaml")

case "$STACK" in
  pg-redis)
    src="$B_WORK/nest"
    fetch_git "$PIN_NEST_REPO" "$PIN_NEST_SHA" "$src"
    install() { (cd "$src" && rm -rf node_modules && npm ci --legacy-peer-deps --loglevel=error --no-audit --no-fund >/dev/null); }
    note "$E node=$(node --version) npm=$(npm --version)"
    ;;
  mysql-es)
    src="$B_WORK/py"
    mkdir -p "$src"
    superset_reqs "$src/requirements.txt"
    install() { rm -rf "$src/venv" && python3 -m venv "$src/venv" && "$src/venv/bin/pip" install -q --disable-pip-version-check -r "$src/requirements.txt"; }
    note "$E python=$(python3 --version | tr ' ' '_')"
    ;;
esac
# Warm the package cache once (not measured), as a restored actions/cache would.
install

clean() {
  docker compose "${CF[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  docker compose "${CF[@]}" config --images | xargs -r docker rmi -f >/dev/null 2>&1 || true
}

measure() {
  local v="$1" t0 ti tu bg=0 rc=0
  clean
  sync
  t0=$(now_ms)
  if [ "$v" = prepull ]; then
    docker compose "${CF[@]}" pull -q >"$B_LOGS/$E-pull.log" 2>&1 &
    bg=$!
  fi
  install
  ti=$(now_ms)
  if [ "$bg" -ne 0 ]; then
    # 1 when the background pull ended before the install ended.
    if kill -0 "$bg" 2>/dev/null; then emit "$E" "$v" pull_done_first 0; else emit "$E" "$v" pull_done_first 1; fi
  fi
  docker compose "${CF[@]}" up -d --wait --quiet-pull >"$B_LOGS/$E-up.log" 2>&1 || rc=$?
  tu=$(now_ms)
  if [ "$bg" -ne 0 ]; then
    wait "$bg" || note "$E background pull failed (the up step pulled again)"
  fi
  if [ "$rc" -ne 0 ]; then
    tail -n 30 "$B_LOGS/$E-up.log" >&2
    emit "$E" "$v" failed 1
    return 0
  fi
  emit "$E" "$v" total_ms $((tu - t0))
  emit "$E" "$v" install_ms $((ti - t0))
  emit "$E" "$v" up_ms $((tu - ti))
}

for r in $(seq 1 "$X_ROUNDS"); do
  if [ $((r % 2)) -eq 1 ]; then order=(off prepull); else order=(prepull off); fi
  for v in "${order[@]}"; do measure "$v"; done
done
clean
