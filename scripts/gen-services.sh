#!/usr/bin/env bash
# Print the services entries of all pit presets, for the writer of suite-services.yml.
# Usage: scripts/gen-services.sh [pit binary]
set -euo pipefail
pit=${1:-pit}
for name in postgres mysql mariadb redis valkey mongodb elasticsearch opensearch; do
  echo "## $name: preset entry (no command key)"
  "$pit" garage preset "$name" --format services --no-command
  echo "## $name: command entry"
  "$pit" garage preset "$name" --format services
  echo
done
