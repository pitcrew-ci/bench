#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
ref=$(image_ref alpine)
set +e
docker run --rm --memory 512m --memory-swap 512m --tmpfs /data:size=2g "$ref" \
  sh -c 'dd if=/dev/zero of=/data/f bs=1M count=1024'
echo "$?" > "$BENCH_RUN_DIR/rc"
