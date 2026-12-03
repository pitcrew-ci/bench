#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
root=$(repo_root)
python3 -m venv "$BENCH_WORK/venv"
"$BENCH_WORK/venv/bin/pip" install -q --require-hashes -r "$BENCH_CELL_DIR/requirements.txt"
# Pull the images, so that no run has a pull in its time.
docker pull -q "$(lock_value "$root" postgres)" >/dev/null
docker pull -q "$(lock_value "$root" mongodb)" >/dev/null
