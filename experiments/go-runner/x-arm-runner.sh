#!/usr/bin/env bash
# x-arm-runner: the same CPU-bound work on ubuntu-24.04 (x64) and
# ubuntu-24.04-arm. The variant is the runner label, so this is not a
# paired design: each job runs one label, and the jobs are compared.
#   go_ms:    cold go build of hugo (the n-cpu-go pin), empty GOCACHE
#   cargo_ms: cargo build --release of ripgrep (the n-cpu-rust pin),
#             new target folder
# Usage: x-arm-runner.sh <off|arm>
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-arm-runner
V="$1"
export GOMODCACHE="$G_WORK/modcache" GOCACHE="$G_WORK/gocache" GOTOOLCHAIN=local GOFLAGS=-mod=mod
HUGO="$G_WORK/hugo"
RG="$G_WORK/rg"
fetch_src "$HUGO_REPO" "$HUGO_SHA" "$HUGO"
(cd "$HUGO" && go mod download)
fetch_src "$RG_REPO" "$RG_SHA" "$RG"
(cd "$RG" && cargo fetch --locked -q)
note "workload $HUGO_REPO@$HUGO_SHA go build; $RG_REPO@$RG_SHA cargo build --release"

# Round 0 warms the page cache and is not recorded.
for r in $(seq 0 "$X_ROUNDS"); do
  (cd "$HUGO" && go clean -cache)
  rm -rf "$RG/target"
  sync
  tg=$(ms bash -c "cd '$HUGO' && go build -o hugo .")
  tc=$(ms bash -c "cd '$RG' && cargo build --release --locked --offline -q")
  [ "$r" = 0 ] && continue
  emit "$EXP" "$V" go_ms "$tg"
  emit "$EXP" "$V" cargo_ms "$tc"
done
note "verify arch=$(uname -m) hugo_bin=$(file -b "$HUGO/hugo" | cut -d, -f1-2 | tr ' ' '_')"
