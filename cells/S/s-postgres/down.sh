#!/usr/bin/env bash
set -euo pipefail
# A checkpoint after the run lets Postgres recycle the WAL. The tuned variants set
# a long checkpoint timeout, and the WAL of earlier runs can fill a small tmpfs.
name="BENCH_SVC_$(printf '%s' "$BENCH_VARIANT" | tr '[:lower:]-' '[:upper:]_')_ID"
docker exec "${!name}" psql -U postgres -qc CHECKPOINT >/dev/null 2>&1 || true
exec bash "$BENCH_CELL_DIR/../common/down.sh"
