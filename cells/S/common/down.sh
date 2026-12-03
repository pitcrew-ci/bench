#!/usr/bin/env bash
set -euo pipefail
# The driver cleans up each case. Pause the container again.
name="BENCH_SVC_$(printf '%s' "$BENCH_VARIANT" | tr '[:lower:]-' '[:upper:]_')_ID"
docker pause "${!name}" >/dev/null 2>&1 || true
