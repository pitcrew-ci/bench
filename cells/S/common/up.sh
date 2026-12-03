#!/usr/bin/env bash
set -euo pipefail
name="BENCH_SVC_$(printf '%s' "$BENCH_VARIANT" | tr '[:lower:]-' '[:upper:]_')_ID"
docker unpause "${!name}" >/dev/null
