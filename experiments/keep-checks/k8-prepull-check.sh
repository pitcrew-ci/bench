#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# K8: background pull of service images (pit garage prepull).
# Usage: k8-prepull-check.sh <pg-redis|mysql-es>
#   pg-redis: postgres 17 + redis 8; the install step is "npm ci" of nest (warm npm cache)
#   mysql-es: mysql 8.4 + elasticsearch 8; the install step is "pip install" of the
#             Superset requirements into a new venv (warm pip cache)
# Variants: off      the install, then "docker compose up -d --wait" (pulls the images)
#           prepull  k8-prepull.sh --compose FILE (returns at once), the install,
#                    then the same "up"
# Before each measurement: no stack images in the store, no node_modules or venv.
# Metrics: total_ms (start to a healthy stack), install_ms, up_ms, prepull_call_ms.
# Must-be-true checks (once per job):
#   k8-bad: a bad image name does not fail the prepull call, does not stop the
#           job before the start step, and a later start of the good stack works.
#   k8-overlap: `docker compose up` right after the prepull (a running pull)
#           loads the same bytes as `up` alone (rx_mb from the network counter).
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
STACK="$1"
E="k8-$STACK"
X_PG_IMAGE=$(lock_image postgres)
X_REDIS_IMAGE=$(lock_image redis)
X_MYSQL_IMAGE=$(lock_image mysql)
X_ELASTICSEARCH_IMAGE=$(lock_image elasticsearch)
X_ES_IMAGE=$X_ELASTICSEARCH_IMAGE
export X_PG_IMAGE X_REDIS_IMAGE X_MYSQL_IMAGE X_ES_IMAGE
COMPOSE_FILE="$KC_DIR/compose/$STACK.yaml"
CF=(-p kc -f "$COMPOSE_FILE")
export PIT_RESULTS="$KC_WORK/pit-results"
PREPULL="$KC_DIR/k8-prepull.sh"
LOGS="$KC_WORK/k8-logs"
mkdir -p "$LOGS"
kc_facts

case "$STACK" in
  pg-redis)
    src="$KC_WORK/nest"
    fetch_pin "$NEST_REPO" "$NEST_SHA" "$src"
    install() { (cd "$src" && rm -rf node_modules && npm ci --legacy-peer-deps --loglevel=error --no-audit --no-fund >/dev/null); }
    ;;
  mysql-es)
    src="$KC_WORK/py"
    mkdir -p "$src"
    curl -fsSL --retry 3 "$SUPERSET_REQ" | grep -vE '^\s*-e ' >"$src/requirements.txt"
    install() { rm -rf "$src/venv" && python3 -m venv "$src/venv" && "$src/venv/bin/pip" install -q --disable-pip-version-check -r "$src/requirements.txt"; }
    ;;
  *) echo "unknown stack $STACK" >&2; exit 1 ;;
esac
# Warm the package cache once (not measured), as a restored actions/cache would.
install

clean() {
  docker compose "${CF[@]}" down -v --remove-orphans >/dev/null 2>&1 || true
  docker compose "${CF[@]}" config --images | xargs -r docker rmi -f >/dev/null 2>&1 || true
}

measure() {
  local v="$1" t0 tc ti tu rc=0 call=0
  clean
  sync
  t0=$(now_ms)
  if [ "$v" = prepull ]; then
    "$PREPULL" --compose "$COMPOSE_FILE" >/dev/null
    call=$(($(now_ms) - t0))
  fi
  tc=$(now_ms)
  install
  ti=$(now_ms)
  docker compose "${CF[@]}" up -d --wait --quiet-pull >"$LOGS/up.log" 2>&1 || rc=$?
  tu=$(now_ms)
  [ "$v" = prepull ] && "$PREPULL" --wait >"$LOGS/wait.log"
  if [ "$rc" -ne 0 ]; then
    tail -n 30 "$LOGS/up.log" >&2
    emit "$E" "$v" failed 1
    return 0
  fi
  emit "$E" "$v" total_ms $((tu - t0))
  emit "$E" "$v" install_ms $((ti - tc))
  emit "$E" "$v" up_ms $((tu - ti))
  emit "$E" "$v" prepull_call_ms "$call"
}

rx_bytes() {
  local dev
  dev=$(ip route show default | awk '{print $5; exit}')
  cat "/sys/class/net/$dev/statistics/rx_bytes"
}

for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" off prepull); do measure "$v"; done
done

# Must be true: a bad image name does not fail the job.
clean
rc=0
t0=$(now_ms)
"$PREPULL" registry.invalid/kc/none:1 "$(docker compose "${CF[@]}" config --images | head -1)" >/dev/null || rc=$?
emit "$E-bad" prepull call_rc "$rc"
emit "$E-bad" prepull call_ms $((t0 = $(now_ms) - t0))
echo "the job goes on after the bad prepull"
"$PREPULL" --wait >"$LOGS/bad-wait.log" || true
note "verify bad_wait=$(tr '\n' '|' <"$LOGS/bad-wait.log" | cut -c1-300)"
emit "$E-bad" prepull failed_lines "$(grep -c '^prepull failed' "$LOGS/bad-wait.log" || true)"
emit "$E-bad" prepull ok_lines "$(grep -c '^prepull ok' "$LOGS/bad-wait.log" || true)"
rc=0
docker compose "${CF[@]}" up -d --wait --quiet-pull >"$LOGS/up-after-bad.log" 2>&1 || rc=$?
emit "$E-bad" prepull start_after_bad_rc "$rc"
docker compose "${CF[@]}" down -v --remove-orphans >/dev/null 2>&1 || true

# Must be true: `up` during a running pull does not load a layer two times.
# single: `up` alone. overlap: the prepull call, then `up` at once.
for v in single overlap; do
  clean
  sync
  b0=$(rx_bytes)
  t0=$(now_ms)
  if [ "$v" = overlap ]; then "$PREPULL" --compose "$COMPOSE_FILE" >/dev/null; fi
  docker compose "${CF[@]}" up -d --wait --quiet-pull >"$LOGS/up-$v.log" 2>&1 || emit "$E-overlap" "$v" failed 1
  t1=$(now_ms)
  [ "$v" = overlap ] && "$PREPULL" --wait >/dev/null
  b1=$(rx_bytes)
  emit "$E-overlap" "$v" up_ms $((t1 - t0))
  emit "$E-overlap" "$v" rx_mb $(((b1 - b0) / 1048576))
done
clean
