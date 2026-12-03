#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
python3 -m venv "$BENCH_WORK/venv"
"$BENCH_WORK/venv/bin/pip" install -q --require-hashes -r "$BENCH_CELL_DIR/../requirements.txt"
# The preset variant gets the settings that a services entry cannot hold.
# No --restart: Docker removes a tmpfs mount when a container stops.
if [ -n "${BENCH_SVC_PRESET_ID:-}" ]; then
  case "$(bench_service)" in
    postgres | mysql | mariadb | redis | valkey)
      pit garage apply "$(bench_service)" --container "$BENCH_SVC_PRESET_ID"
      ;;
  esac
fi
# Pause every container of the cell. up.sh unpauses the one under test.
for id in $(bench_containers); do
  docker pause "$id" >/dev/null
done
