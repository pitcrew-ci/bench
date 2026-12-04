#!/usr/bin/env bash
set -euo pipefail
# The SQL Server image has only an amd64 build. Stop with a clear reason on other CPUs.
if [ "$(uname -m)" != "x86_64" ]; then
  echo "s-mssql: skipped. The SQL Server 2022 image has no arm64 build; this host is $(uname -m)." >&2
  exit 1
fi
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
python3 -m venv "$BENCH_WORK/venv"
"$BENCH_WORK/venv/bin/pip" install -q --require-hashes -r "$BENCH_CELL_DIR/../requirements.txt"
# The tmpfs entry can stop at once: SQL Server can refuse a data folder on tmpfs.
# Pause only the containers that run. up.sh reports the others.
for id in $(bench_containers); do
  if [ "$(docker inspect -f '{{.State.Running}}' "$id")" = "true" ]; then
    docker pause "$id" >/dev/null
  fi
done
