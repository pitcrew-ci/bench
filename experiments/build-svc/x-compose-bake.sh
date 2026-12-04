#!/usr/bin/env bash
# x-compose-bake: "docker compose build" with and without the delegation to "buildx bake".
# Variants: off         the runner default (COMPOSE_BAKE not set)
#           bake-false  COMPOSE_BAKE=false
#           bake-true   COMPOSE_BAKE=true
# Workload: compose/bake.yaml, three services from one Dockerfile (node_exporter).
# Before each build: no build cache, no images (as on a fresh runner).
# Verification: the count of new build records in "docker buildx history ls".
set -euo pipefail
# shellcheck source=experiments/build-svc/lib.sh
source "$(dirname "$0")/lib.sh"
E=x-compose-bake
X_CTX="$B_WORK/ne"
prep_go "$X_CTX" "$PIN_NE_REPO" "$PIN_NE_SHA"
export X_CTX X_GOLANG="$IMG_GOLANG" X_RUNTIME="$IMG_DEBIAN"
CF=(-p x3c -f "$B_DIR/compose/bake.yaml")
note "$E compose=$(docker compose version --short) buildx=$(docker buildx version | awk '{print $2}') builder=$(docker buildx inspect | awk '/^Driver:/ {print $2}')"
if COMPOSE_BAKE=true docker compose "${CF[@]}" build --print >"$B_LOGS/$E-print.json" 2>&1; then
  note "$E bake_print_targets=$(jq -c '.target | keys' "$B_LOGS/$E-print.json" 2>/dev/null || echo unreadable)"
else
  note "$E bake_print=failed"
fi

records() { docker buildx history ls --format '{{.Ref}}' 2>/dev/null | sort; }

build() {
  local v="$1" log="$B_LOGS/$E-$1.log"
  docker image ls -q 'x3c-bake-*' | sort -u | xargs -r docker rmi -f >/dev/null 2>&1 || true
  docker image ls -q golang | sort -u | xargs -r docker rmi -f >/dev/null 2>&1 || true
  docker image ls -q debian | sort -u | xargs -r docker rmi -f >/dev/null 2>&1 || true
  docker builder prune -af >/dev/null
  records >"$B_WORK/records.before"
  case "$v" in
    off) timed "$log" env -u COMPOSE_BAKE docker compose "${CF[@]}" build ;;
    bake-false) timed "$log" env COMPOSE_BAKE=false docker compose "${CF[@]}" build ;;
    bake-true) timed "$log" env COMPOSE_BAKE=true docker compose "${CF[@]}" build ;;
  esac || { emit "$E" "$v" failed 1; return 0; }
  emit "$E" "$v" build_ms "$T_MS"
  emit "$E" "$v" build_records "$(records | comm -13 "$B_WORK/records.before" - | wc -l)"
}

for r in $(seq 1 "$X_ROUNDS"); do
  vs=(off bake-false bake-true)
  for i in 0 1 2; do build "${vs[$(((i + r) % 3))]}"; done
done
