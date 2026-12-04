#!/usr/bin/env bash
# Prototype of `pit undercut --igzip` and `--igzip=install` (decisions 2a to 2c).
# Usage: k2-shim.sh <shim dir> <on|install>
# - Looks for igzip in PATH. With "install" and no igzip: apt-get install -y isal.
# - Makes the folder with the programs gzip and gunzip. Each program is a small
#   shell script here. pit would use links to its own program.
#   A plain decompression goes to igzip. All other calls go to the system gzip.
# - With KC_APPEND_PATH=1 the shim folder goes to GITHUB_PATH.
# Prints one result line. Exit 0 also when igzip is absent (a skip line).
set -euo pipefail
shim="$1" mode="$2"

if ! command -v igzip >/dev/null; then
  if [ "$mode" != install ]; then
    echo "igzip skipped: igzip not found (Ubuntu package isal)"
    exit 0
  fi
  if ! sudo apt-get install -y -qq isal >/dev/null 2>&1; then
    echo "note: apt-get install failed without apt-get update; one update ran" >&2
    sudo apt-get update -qq >/dev/null
    sudo apt-get install -y -qq isal >/dev/null
    echo "apt_update_needed=1" >"$shim.apt"
  fi
fi
igzip_bin=$(command -v igzip)
gzip_bin=$(command -v gzip)

mkdir -p "$shim"
cat >"$shim/gzip" <<SH
#!/bin/sh
# Shim: a plain decompression goes to igzip. Other calls go to the system gzip.
name=\${0##*/}
d=0
plain=1
for a in "\$@"; do
  case "\$a" in
    -d|--decompress|--uncompress) d=1 ;;
    -c|--stdout) ;;
    -dc|-cd) d=1 ;;
    -*) plain=0 ;;
  esac
done
[ "\$name" = gunzip ] && d=1
if [ "\$d" = 1 ] && [ "\$plain" = 1 ]; then
  if [ "\$name" = gunzip ]; then exec "$igzip_bin" -d "\$@"; fi
  exec "$igzip_bin" "\$@"
fi
if [ "\$name" = gunzip ]; then exec "$gzip_bin" -d "\$@"; fi
exec "$gzip_bin" "\$@"
SH
chmod +x "$shim/gzip"
ln -sf gzip "$shim/gunzip"
if [ "${KC_APPEND_PATH:-0}" = 1 ] && [ -n "${GITHUB_PATH:-}" ]; then echo "$shim" >>"$GITHUB_PATH"; fi
echo "igzip shim ready: $igzip_bin"
