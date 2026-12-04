#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
command -v fio > /dev/null || { sudo -n apt-get update -qq; sudo -n apt-get install -y -qq fio; }
docker pull -q "$(image_ref mysql)" > /dev/null
