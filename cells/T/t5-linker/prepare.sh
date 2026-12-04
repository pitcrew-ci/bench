#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
fetch_src
command -v mold > /dev/null || { sudo -n apt-get update -qq; sudo -n apt-get install -y -qq mold; }
cd "$BENCH_WORK/src" || exit 1
cargo fetch --locked
for v in off mold; do
  flags=""
  if [ "$v" = mold ]; then
    flags="-C link-arg=-fuse-ld=mold"
  fi
  RUSTFLAGS="$flags" CARGO_TARGET_DIR="$BENCH_WORK/target-$v" cargo build --release --locked --offline
done
