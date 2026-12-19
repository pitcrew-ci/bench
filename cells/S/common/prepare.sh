#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
python3 -m venv "$BENCH_WORK/venv"
"$BENCH_WORK/venv/bin/pip" install -q --require-hashes -r "$BENCH_CELL_DIR/../requirements.txt"
# The preset variant gets the settings that a services entry cannot hold.
# The aof-preset variant gets the same settings on a container that has AOF on.
# No --restart: Docker removes a tmpfs mount when a container stops.
for id in "${BENCH_SVC_PRESET_ID:-}" "${BENCH_SVC_AOF_PRESET_ID:-}"; do
  if [ -n "$id" ]; then
    case "$(bench_service)" in
      postgres | mysql | mariadb | redis | valkey)
        pit garage apply "$(bench_service)" --container "$id"
        ;;
    esac
  fi
done
# Pause every container of the cell. up.sh unpauses the one under test.
for id in $(bench_containers); do
  docker pause "$id" >/dev/null
done
