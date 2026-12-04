#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x-native-jobs: parallel native builds inside package installs.
# Variants: off (default environment), jobs (MAKEFLAGS=-jN, CMAKE_BUILD_PARALLEL_LEVEL=N,
# JOBS=max, npm_config_jobs=max), jobs-ccache (jobs + ccache with a folder that an
# earlier build filled, as after a restore).
# Workloads (X_WL): classic-level (node-gyp, leveldb and snappy, many C++ files),
# sqlite3 (prebuild-install, then node-gyp; the SQLite amalgamation is one large C file), lxml (pip, setuptools, from the sdist).
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=x-native-jobs
X_WL="${X_WL:-classic-level sqlite3 lxml}"
unset MAKEFLAGS CMAKE_BUILD_PARALLEL_LEVEL JOBS npm_config_jobs CC CXX
pn_facts
N=$(nproc)
command -v ccache >/dev/null || sudo apt-get install -y -qq ccache >/dev/null
sudo apt-get install -y -qq libxml2-dev libxslt1-dev >/dev/null
note "facts ccache=$(ccache --version | head -1 | awk '{print $3}') python=$(python3 -V | tr ' ' '_')"
export CCACHE_DIR="$WORK/ccache" CCACHE_BASEDIR="$WORK" CCACHE_NOHASHDIR=1
mkdir -p "$WORK/tmp"
export TMPDIR="$WORK/tmp"

# The sdist of lxml and its build requirements, for an offline build with no wheel cache.
python3 -m venv "$WORK/pyve"
"$WORK/pyve/bin/pip" download -q -d "$WORK/dl" --no-binary lxml --no-deps lxml==6.2.1
"$WORK/pyve/bin/pip" download -q -d "$WORK/dl" setuptools wheel "cython>=3.1"

venv() {
  case "$1" in
    off) echo "X3A_NONE=1" ;;
    jobs) echo "MAKEFLAGS=-j$N CMAKE_BUILD_PARALLEL_LEVEL=$N JOBS=max npm_config_jobs=max" ;;
    jobs-ccache) echo "MAKEFLAGS=-j$N CMAKE_BUILD_PARALLEL_LEVEL=$N JOBS=max npm_config_jobs=max CC=ccache_gcc CXX=ccache_g++" ;;
  esac
}
# "ccache gcc" has a space, so the variants use small wrapper scripts.
mkdir -p "$WORK/bin"
printf '#!/bin/sh\nexec ccache gcc "$@"\n' >"$WORK/bin/ccache_gcc"
printf '#!/bin/sh\nexec ccache g++ "$@"\n' >"$WORK/bin/ccache_g++"
chmod +x "$WORK/bin/ccache_gcc" "$WORK/bin/ccache_g++"
export PATH="$WORK/bin:$PATH"

w_npm() {
  # w_npm <package@version>
  rm -rf "$WORK/np"
  mkdir -p "$WORK/np"
  (cd "$WORK/np" && echo '{"name":"x","version":"1.0.0"}' >package.json &&
    npm_config_build_from_source=true npm install --no-audit --no-fund --loglevel=error "$1" >/dev/null)
}
w_classic_level() { w_npm classic-level@3.0.0 && (cd "$WORK/np" && node -e "require('classic-level')"); }
w_sqlite3() { w_npm sqlite3@6.0.1 && (cd "$WORK/np" && node -e "new (require('sqlite3').Database)(':memory:')"); }
w_lxml() {
  rm -rf "$WORK/lx"
  python3 -m venv "$WORK/lx"
  "$WORK/lx/bin/pip" install -q --no-cache-dir --no-index --find-links "$WORK/dl" lxml==6.2.1
  "$WORK/lx/bin/python" -c "import lxml.etree"
}

# Sample the count of compiler processes that run at the same time.
sampler() {
  local max=0 c
  while [ -e "$WORK/sampling" ]; do
    c=$(pgrep -c -x 'cc1|cc1plus' || true)
    [ "$c" -gt "$max" ] && max=$c
    echo "$max" >"$WORK/maxcc"
    sleep 0.1
  done
}

run_v() {
  # run_v <variant> <workload>
  local v="$1" w="$2" rc=0 t0
  touch "$WORK/sampling"
  echo 0 >"$WORK/maxcc"
  sampler &
  t0=$(now_ms)
  # shellcheck disable=SC2046
  env $(venv "$v") bash -c "$(declare -f w_npm "w_${w//-/_}"); w_${w//-/_}" || rc=$?
  local dt=$(($(now_ms) - t0))
  rm -f "$WORK/sampling"
  wait
  if [ "$rc" -ne 0 ]; then note "fail $E $v $w rc=$rc"; return 0; fi
  emit "$E" "$v" "${w//-/_}_ms" "$dt"
  emit "$E" "$v" "${w//-/_}_maxcc" "$(cat "$WORK/maxcc")"
}

# Warm-up: npm cache, node-gyp headers, and the ccache folder (not timed).
for w in $X_WL; do run_v jobs-ccache "$w" >/dev/null; done
ccache -z >/dev/null
sed -i '/ x-native-jobs jobs-ccache /d' "$X_OUT"

for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" off jobs jobs-ccache); do
    for w in $X_WL; do run_v "$v" "$w"; done
  done
done
note "verify ccache $(ccache -s | tr -s ' ' | tr '\n' ';' | tr ' ' '_')"
