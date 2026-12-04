#!/usr/bin/env bash
# x-buildkit-cache-backend: which remote layer cache pays for itself on a fresh runner.
# Usage: x-buildkit-cache-backend.sh <scenario>
#   scenario nochange: the source is the same as in the cache
#   scenario src:      one Go source file changes in each round
#   scenario dep:      go.mod changes in each round (the module download and the compile run again)
# Variants (docker-container builder; its state is pruned before each build):
#   off:          no remote cache
#   gha-min:      --cache-to type=gha,mode=min
#   gha-max:      --cache-to type=gha,mode=max
#   gha-max-zstd: as gha-max, with zstd compression level 3
#   reg-max-zstd: --cache-to type=registry (ghcr.io/pitcrew-ci/bench-cache), mode=max, zstd level 3
# Workload: prometheus/node_exporter (Dockerfile.go, no cache mounts).
# Metric: ms of the build command, with cache import and export.
set -euo pipefail
# shellcheck source=experiments/build-svc/lib.sh
source "$(dirname "$0")/lib.sh"
SC="$1"
E="x-buildkit-cache-backend-$SC"
VARIANTS=(off gha-min gha-max gha-max-zstd reg-max-zstd)
ctx="$B_WORK/ne"
prep_go "$ctx" "$PIN_NE_REPO" "$PIN_NE_SHA"
REG="ghcr.io/pitcrew-ci/bench-cache"
TAG_BASE="x3c-${GITHUB_RUN_ID:-local}-${X_JOB:-0}-$SC"
builder_create x3c
note "$E buildkit=$(docker buildx inspect x3c | awk '/BuildKit version:/ {print $3}')"
note "$E actions_cache_v2=${ACTIONS_CACHE_SERVICE_V2:-unset} results_url_set=$([ -n "${ACTIONS_RESULTS_URL:-}" ] && echo yes || echo no)"

cache_args() {
  local v="$1" scope="$TAG_BASE-$1"
  case "$v" in
    off) ;;
    gha-min) echo "--cache-from type=gha,scope=$scope --cache-to type=gha,scope=$scope,mode=min" ;;
    gha-max) echo "--cache-from type=gha,scope=$scope --cache-to type=gha,scope=$scope,mode=max" ;;
    gha-max-zstd) echo "--cache-from type=gha,scope=$scope --cache-to type=gha,scope=$scope,mode=max,compression=zstd,compression-level=3,force-compression=true" ;;
    reg-max-zstd) echo "--cache-from type=registry,ref=$REG:$scope --cache-to type=registry,ref=$REG:$scope,mode=max,compression=zstd,compression-level=3,force-compression=true,oci-mediatypes=true,image-manifest=true" ;;
  esac
}

mutate() {
  # mutate <round>: the change of the scenario.
  case "$SC" in
    nochange) ;;
    src) printf 'package main\n\nconst x3cRound = "%s"\n' "$1" >"$ctx/x3c_round.go" ;;
    dep) git -C "$ctx" checkout -q go.mod && printf '\n// x3c round %s\n' "$1" >>"$ctx/go.mod" ;;
  esac
}

build() {
  # build <variant> <round> [measure]
  local v="$1" r="$2" log="$B_LOGS/$E-$1-$2.log" ca
  read -r -a ca <<<"$(cache_args "$v")"
  builder_reset x3c
  if ! timed "$log" docker buildx build --progress=plain --builder x3c "${GO_ARGS[@]}" \
      -f "$ctx/Dockerfile.go" --target runtime --output type=cacheonly "${ca[@]}" "$ctx"; then
    [ "${3:-}" = measure ] && emit "$E" "$v" failed 1
    return 0
  fi
  [ "${3:-}" = measure ] || return 0
  emit "$E" "$v" build_ms "$T_MS"
  emit "$E" "$v" export_ms "$(plain_ms "$log" '^exporting cache|^exporting to')"
  emit "$E" "$v" import_manifest_ms "$(plain_ms "$log" '^importing cache manifest')"
  emit "$E" "$v" cached_steps "$(grep -cE '^#[0-9]+ CACHED' "$log" || true)"
}

# Fill each cache once with the state of round 0 (not measured).
mutate 0
for v in "${VARIANTS[@]}"; do [ "$v" = off ] || build "$v" 0; done
for r in $(seq 1 "$X_ROUNDS"); do
  mutate "$r"
  # Rotate the order of the variants in each round.
  n=${#VARIANTS[@]}
  for i in $(seq 0 $((n - 1))); do
    build "${VARIANTS[$(((i + r) % n))]}" "$r" measure
  done
done
# The size of the registry cache.
if docker buildx imagetools inspect --raw "$REG:$TAG_BASE-reg-max-zstd" >"$B_WORK/reg.json" 2>/dev/null; then
  note "$E reg_cache_mb=$(jq '[.layers[]?.size] | add / 1048576 | floor' "$B_WORK/reg.json") zstd_layers=$(jq '[.layers[]?.mediaType | select(test("zstd"))] | length' "$B_WORK/reg.json") layers=$(jq '.layers | length' "$B_WORK/reg.json")"
fi
