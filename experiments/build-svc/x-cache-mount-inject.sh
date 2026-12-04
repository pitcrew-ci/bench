#!/usr/bin/env bash
# x-cache-mount-inject: keep the BuildKit cache mounts (Go module cache and build cache) between jobs.
# Variants (the builder state is pruned before each round, as on a fresh runner):
#   off:          Dockerfile.go-mounts; the cache mounts start empty
#   inject:       unpack the saved archive, fill the mounts with a helper build, build,
#                 copy the mounts out with a second helper build, pack them with zstd -3
#   inject-zstd1: the same with zstd -1
# Change in each round: a line in go.mod (the layers from "go mod download" on run again,
# but the dependency set stays the same). A real version bump compiles more packages.
# Workload: cli/cli (cmd/gh).
# The transfer of the archive to and from the actions cache is not in this loop.
# The workflow measures one real save and restore of the archive after this script.
set -euo pipefail
# shellcheck source=experiments/build-svc/lib.sh
source "$(dirname "$0")/lib.sh"
E=x-cache-mount-inject
ctx="$B_WORK/gh"
prep_go "$ctx" "$PIN_GH_REPO" "$PIN_GH_SHA"
cp "$B_DIR/docker/Dockerfile.inject" "$B_DIR/docker/Dockerfile.extract" "$B_WORK/"
ARCH_DIR="${X_ARCHIVE_DIR:-$B_WORK/archive}"
mkdir -p "$ARCH_DIR"
builder_create x3c
note "$E buildkit=$(docker buildx inspect x3c | awk '/BuildKit version:/ {print $3}')"
BA=(--build-arg "BUSYBOX=$IMG_BUSYBOX")
gh_args=("${GO_ARGS[@]}" --build-arg PKG=./cmd/gh --target runtime -f "$ctx/Dockerfile.go-mounts" --output type=cacheonly)

main_build() {
  local v="$1" r="$2" log="$B_LOGS/$E-$1-$2.log"
  timed "$log" docker buildx build --progress=plain --builder x3c "${gh_args[@]}" "$ctx"
  B_MS=$T_MS
  COMPILED=$(grep -oE 'x3c compiled=[0-9]+' "$log" | tail -1 | cut -d= -f2)
}

extract() {
  # extract <zstd level> <archive>: copy the mounts out and pack them.
  local lvl="$1" out="$2" log="$B_LOGS/$E-extract.log"
  timed "$log" bash -c "set -o pipefail; docker buildx build --progress=plain --builder x3c ${BA[*]} \
    --build-arg NONCE=$RANDOM$RANDOM -f '$B_WORK/Dockerfile.extract' --output type=tar,dest=- '$B_WORK' \
    | zstd -q -T0 -$lvl -o '$out' -f"
}

inject() {
  # inject <archive>: unpack the archive and fill the mounts.
  local arc="$1" seed="$B_WORK/seed" log="$B_LOGS/$E-inject.log" t0
  sudo rm -rf "$seed"
  mkdir -p "$seed"
  t0=$(now_ms)
  zstd -q -d -c "$arc" | tar -x -C "$seed"
  UNPACK_MS=$(($(now_ms) - t0))
  timed "$log" docker buildx build --progress=plain --builder x3c "${BA[@]}" --build-arg NONCE="$RANDOM$RANDOM" \
    --build-context "seed=$seed" -f "$B_WORK/Dockerfile.inject" --output type=cacheonly "$B_WORK"
  INJECT_MS=$T_MS
  note "$E inject $(grep -oE 'x3c mount gomod=[0-9]+MB gobuild=[0-9]+MB' "$log" | tail -1 | tr ' ' '_')"
}

# Round 0 (not measured): fill the mounts once and save the first archives.
git -C "$ctx" checkout -q go.mod
builder_reset x3c
main_build seed 0
for lvl in 3 1; do extract "$lvl" "$ARCH_DIR/mounts-zstd$lvl.tar.zst"; done
note "$E archive_mb_zstd3=$(( $(stat -c %s "$ARCH_DIR/mounts-zstd3.tar.zst") / 1048576 )) archive_mb_zstd1=$(( $(stat -c %s "$ARCH_DIR/mounts-zstd1.tar.zst") / 1048576 ))"

for r in $(seq 1 "$X_ROUNDS"); do
  git -C "$ctx" checkout -q go.mod
  printf '\n// x3c round %s\n' "$r" >>"$ctx/go.mod"
  if [ $((r % 2)) -eq 1 ]; then order=(off inject inject-zstd1); else order=(inject-zstd1 inject off); fi
  for v in "${order[@]}"; do
    builder_reset x3c
    if [ "$v" = off ]; then
      main_build off "$r"
      emit "$E" off total_ms "$B_MS"
      emit "$E" off build_ms "$B_MS"
      emit "$E" off compiled "$COMPILED"
      continue
    fi
    lvl=3
    [ "$v" = inject-zstd1 ] && lvl=1
    arc="$ARCH_DIR/mounts-zstd$lvl.tar.zst"
    inject "$arc"
    main_build "$v" "$r"
    extract "$lvl" "$arc"
    emit "$E" "$v" total_ms $((UNPACK_MS + INJECT_MS + B_MS + T_MS))
    emit "$E" "$v" unpack_ms "$UNPACK_MS"
    emit "$E" "$v" inject_ms "$INJECT_MS"
    emit "$E" "$v" build_ms "$B_MS"
    emit "$E" "$v" extract_pack_ms "$T_MS"
    emit "$E" "$v" compiled "$COMPILED"
    emit "$E" "$v" archive_mb $(($(stat -c %s "$arc") / 1048576))
  done
done
