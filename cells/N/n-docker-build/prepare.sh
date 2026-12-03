#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
ref=$(image_ref alpine)
mkdir -p "$BENCH_WORK/ctx"
{
  echo "FROM $ref"
  echo "RUN mkdir /f"
  for i in $(seq 1 30); do
    echo "RUN for j in 1 2 3 4 5 6 7 8; do echo layer-$i-\$j > /f/$i-\$j; done"
  done
} > "$BENCH_WORK/ctx/Dockerfile"
docker pull -q "$ref" > /dev/null
