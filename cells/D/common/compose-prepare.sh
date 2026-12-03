#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
root=$(repo_root)
python3 -m venv "$BENCH_WORK/venv"
"$BENCH_WORK/venv/bin/pip" install -q --require-hashes -r "$root/cells/S/requirements.txt"
for pair in "${COMPOSE_IMAGES[@]}"; do
  docker pull -q "$(lock_value "$root" "${pair#*=}")" >/dev/null
done
