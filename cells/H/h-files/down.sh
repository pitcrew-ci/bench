#!/usr/bin/env bash
set -euo pipefail
# The harness removes the tmpfs mount before this hook.
rm -rf "$BENCH_WORK/data"
