#!/usr/bin/env bash
set -euo pipefail
command -v fio >/dev/null || { echo "missing fio (brew install fio)" >&2; exit 1; }
fio --version
