#!/usr/bin/env bash
set -euo pipefail
name="BENCH_SVC_$(printf '%s' "$BENCH_VARIANT" | tr '[:lower:]-' '[:upper:]_')_ID"
# A container that stopped is a result: print why, then fail.
if [ "$(docker inspect -f '{{.State.Running}}' "${!name}")" != "true" ]; then
  echo "s-mssql: the $BENCH_VARIANT container is not running. Last log lines:" >&2
  docker logs --tail 20 "${!name}" >&2 || true
  exit 1
fi
docker unpause "${!name}" >/dev/null
