#!/usr/bin/env bash
# x-multiarch-native: the arm64 half of a linux/amd64,linux/arm64 image, on QEMU or native.
# Usage: x-multiarch-native.sh <workload> <role>
#   workload go: prometheus/node_exporter; py: the Python service image (Superset requirements)
#   role x64 (ubuntu-24.04):
#     off:       one build for both platforms; arm64 runs in QEMU (docker/setup-qemu-action way)
#     amd64-leg: the amd64 half alone (the x64 job of a native matrix)
#     cross:     go only; both platforms, Go cross compiles on the build platform
#     merge:     "imagetools create" of the two halves (the last job of a native matrix)
#   role arm (ubuntu-24.04-arm):
#     arm64-leg: the arm64 half alone, native
# Each build starts with an empty builder state and pushes to a local registry.
# A native matrix takes about max(amd64-leg, arm64-leg) + merge + the start of more jobs.
set -euo pipefail
# shellcheck source=experiments/build-svc/lib.sh
source "$(dirname "$0")/lib.sh"
W="$1"
ROLE="$2"
E="x-multiarch-native-$W"
case "$W" in
  go)
    ctx="$B_WORK/ne"
    prep_go "$ctx" "$PIN_NE_REPO" "$PIN_NE_SHA"
    args=("${GO_ARGS[@]}" --target runtime -f "$ctx/Dockerfile.go")
    ;;
  py)
    ctx="$B_WORK/py"
    prep_py "$ctx"
    args=("${PY_ARGS[@]}" --target runtime)
    ;;
esac
registry_start
if [ "$ROLE" = x64 ]; then
  docker run --privileged --rm "$IMG_BINFMT" --install arm64 >/dev/null
  note "$E binfmt_aarch64=$(head -1 /proc/sys/fs/binfmt_misc/qemu-aarch64 2>/dev/null || echo missing)"
fi
builder_create x3c
note "$E role=$ROLE arch=$(uname -m) buildkit=$(docker buildx inspect x3c | awk '/BuildKit version:/ {print $3}')"
if [ "$ROLE" = x64 ]; then
  note "$E platforms=$(docker buildx inspect x3c | awk -F': ' '/^Platforms:/ {print $2}' | tr -d ' ')"
fi

build() {
  # build <variant> <round> <platforms> [extra args]
  local v="$1" r="$2" p="$3" log="$B_LOGS/$E-$1-$2.log"
  shift 3
  builder_reset x3c
  if ! timed "$log" docker buildx build --progress=plain --builder x3c --platform "$p" \
      --metadata-file "$B_WORK/meta-$v.json" "${args[@]}" "$@" "$ctx"; then
    emit "$E" "$v" failed 1
    return 1
  fi
  emit "$E" "$v" build_ms "$T_MS"
  if [ "$r" = 1 ]; then
    note "$E $v arch_lines=$(grep -oE 'x3c build arch=[a-z0-9_]+' "$log" | sort -u | cut -d= -f2 | tr '\n' ',')"
  fi
}

by_digest=(--output "type=image,name=localhost:5000/ma,push-by-digest=true,name-canonical=true,push=true")
for r in $(seq 1 "$X_ROUNDS"); do
  if [ "$ROLE" = arm ]; then
    build arm64-leg "$r" linux/arm64 "${by_digest[@]}" || true
    continue
  fi
  build amd64-leg "$r" linux/amd64 "${by_digest[@]}" || true
  if build off "$r" linux/amd64,linux/arm64 --push -t "localhost:5000/ma:off"; then
    a=$(jq -r '."containerimage.digest"' "$B_WORK/meta-amd64-leg.json")
    b=$(docker buildx imagetools inspect --raw localhost:5000/ma:off |
      jq -r '.manifests[] | select(.platform.architecture == "arm64") | .digest')
    t0=$(now_ms)
    docker buildx imagetools create -t localhost:5000/ma:merged "localhost:5000/ma@$a" "localhost:5000/ma@$b" >/dev/null
    emit "$E" merge merge_ms $(($(now_ms) - t0))
  fi
  if [ "$W" = go ]; then
    args=("${GO_ARGS[@]}" --target runtime -f "$ctx/Dockerfile.go-cross")
    build cross "$r" linux/amd64,linux/arm64 --push -t "localhost:5000/ma:cross" || true
    args=("${GO_ARGS[@]}" --target runtime -f "$ctx/Dockerfile.go")
  fi
done
