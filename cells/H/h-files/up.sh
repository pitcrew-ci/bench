#!/usr/bin/env bash
set -euo pipefail
# The harness mounts the tmpfs of the variant tmpfs before this hook.
mkdir -p "$BENCH_WORK/data"
find "$BENCH_WORK/data" -mindepth 1 -delete
