#!/usr/bin/env bash
set -euo pipefail
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/lib.sh"
port=$(svc_port)
mysql -h 127.0.0.1 -P "$port" -u root -e "DROP DATABASE IF EXISTS forge; CREATE DATABASE forge"
