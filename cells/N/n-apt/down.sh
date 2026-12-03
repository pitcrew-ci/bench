#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
sudo -n apt-get remove -y -qq texlive-latex-base > /dev/null
