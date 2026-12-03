#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
sudo -n apt-get update -qq
sudo -n apt-get install -y -qq --download-only texlive-latex-base
