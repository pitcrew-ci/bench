#!/usr/bin/env bash
# x-buildkit-hostcache-bridge: start the BuildKit cache mounts from the Go caches of the runner host.
# The job already built the same code on the host (for example in a test step); that time is
# not counted. Dockerfile.go-bridge names the host caches as build contexts (cache mount "from=").
# Variants (the builder state is pruned before each build):
#   off:            Dockerfile.go-mounts; the cache mounts start empty
#   bridge-matched: the host built with the flags of the image (Go version, CGO_ENABLED=0, -trimpath)
#   bridge-plain:   the host built with plain "go build" (CGO on, no -trimpath), the usual test step
# Change in each round: a line in go.mod. Workload: cli/cli (cmd/gh).
# Verification: the count of compiled packages in the image build ("x3c compiled=").
set -euo pipefail
# shellcheck source=experiments/build-svc/lib.sh
source "$(dirname "$0")/lib.sh"
E=x-buildkit-hostcache-bridge
ctx="$B_WORK/gh"
prep_go "$ctx" "$PIN_GH_REPO" "$PIN_GH_SHA"
note "$E host_go=$(go version | awk '{print $3}') image_go=go$GO_VERSION"
mod="$B_WORK/host-gomod"
export GOMODCACHE="$mod" GOFLAGS=-modcacherw
t0=$(now_ms)
(cd "$ctx" && CGO_ENABLED=0 GOCACHE="$B_WORK/host-gocache-matched" go build -trimpath -o /dev/null ./cmd/gh)
note "$E host_build_matched_ms=$(($(now_ms) - t0))"
t0=$(now_ms)
(cd "$ctx" && GOCACHE="$B_WORK/host-gocache-plain" go build -o /dev/null ./cmd/gh)
note "$E host_build_plain_ms=$(($(now_ms) - t0))"
note "$E host_cache_mb matched=$(du -sm "$B_WORK/host-gocache-matched" | cut -f1) plain=$(du -sm "$B_WORK/host-gocache-plain" | cut -f1) gomod=$(du -sm "$mod" | cut -f1)"
builder_create x3c

build() {
  local v="$1" r="$2" log="$B_LOGS/$E-$1-$2.log" a=()
  case "$v" in
    off) a=(-f "$ctx/Dockerfile.go-mounts") ;;
    bridge-*) a=(-f "$ctx/Dockerfile.go-bridge" --build-context "gomodcache=$mod"
                 --build-context "gocache=$B_WORK/host-gocache-${v#bridge-}") ;;
  esac
  builder_reset x3c
  if ! timed "$log" docker buildx build --progress=plain --builder x3c "${GO_ARGS[@]}" \
      --build-arg PKG=./cmd/gh --target runtime --output type=cacheonly "${a[@]}" "$ctx"; then
    emit "$E" "$v" failed 1
    return 0
  fi
  emit "$E" "$v" build_ms "$T_MS"
  emit "$E" "$v" compiled "$(grep -oE 'x3c compiled=[0-9]+' "$log" | tail -1 | cut -d= -f2)"
  emit "$E" "$v" context_ms "$(plain_ms "$log" '^\[context (gocache|gomodcache)\]|load build context|transferring (gocache|gomodcache)')"
}

for r in $(seq 1 "$X_ROUNDS"); do
  git -C "$ctx" checkout -q go.mod
  printf '\n// x3c round %s\n' "$r" >>"$ctx/go.mod"
  vs=(off bridge-matched bridge-plain)
  for i in 0 1 2; do build "${vs[$(((i + r) % 3))]}" "$r"; done
done
