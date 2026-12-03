#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
cd "$BENCH_WORK/src" || exit 1
# Touch the main file of the program. The run compiles that crate again and links the program.
main=$(git ls-files | grep -E '(^|/)main\.rs$' | head -n 1)
touch "$main"
flags=""
if [ "$BENCH_VARIANT" = mold ]; then
  flags="-C link-arg=-fuse-ld=mold"
fi
RUSTFLAGS="$flags" CARGO_TARGET_DIR="$BENCH_WORK/target-$BENCH_VARIANT" cargo build --release --locked --offline
