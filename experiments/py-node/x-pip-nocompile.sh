#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x-pip-nocompile: install Python packages without the .pyc compile step.
# Variants: off (pip install), nocompile (PIP_COMPILE=0 and two quiet settings),
# uv (uv pip install, no compile by default), uv-compile (uv pip install --compile-bytecode).
# The wheel caches are full. Each round makes a new virtual environment.
# Workloads: wagtail (editable install with the testing extra, then a test subset on SQLite)
# and the pinned requirements of the bench cell d-tc-python (install, then one import line).
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=x-pip-nocompile
PY="${X_PY:-python3}"
pn_facts
unset PIP_COMPILE PIP_NO_COMPILE PYTHONDONTWRITEBYTECODE
WT_TESTS="${X_WT_TESTS:-wagtail.tests}"

fetch_pin wagtail/wagtail bf14d6cb3fecb54a67d0602a8942f2e044b3c71b "$WORK/wagtail"
REQ="$PN_DIR/../../cells/D/d-tc-python/requirements.txt"
"$PY" -m venv "$WORK/uvtool"
"$WORK/uvtool/bin/pip" install -q uv==0.13.13
UV="$WORK/uvtool/bin/uv"
note "facts uv=$("$UV" --version | tr ' ' '_') pip=$("$PY" -m pip --version | awk '{print $2}')"

venv_new() {
  # venv_new <variant> <dir>
  rm -rf "$2"
  case "$1" in
    uv*) "$UV" venv -q -p "$PY" "$2" ;;
    *) "$PY" -m venv "$2" ;;
  esac
}

inst() {
  # inst <variant> <venv> <pip args...>
  local v="$1" ve="$2"
  shift 2
  case "$v" in
    off) "$ve/bin/pip" install -q "$@" ;;
    nocompile) PIP_COMPILE=0 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_PROGRESS_BAR=off "$ve/bin/pip" install -q "$@" ;;
    uv) "$UV" pip install -q -p "$ve/bin/python" "$@" ;;
    uv-compile) "$UV" pip install -q --compile-bytecode -p "$ve/bin/python" "$@" ;;
  esac
}

wt_install() { venv_new "$1" "$WORK/v-$1" && (cd "$WORK/wagtail" && inst "$1" "$WORK/v-$1" -e ".[testing]"); }
wt_test() { (cd "$WORK/wagtail" && "$WORK/v-$1/bin/python" runtests.py --parallel=4 --noinput "$WT_TESTS" >"$WORK/wt-$1.log" 2>&1); }
tc_install() { venv_new "$1" "$WORK/t-$1" && inst "$1" "$WORK/t-$1" --require-hashes -r "$REQ"; }
tc_import() { "$WORK/t-$1/bin/python" -c "import testcontainers.postgres, pymongo, docker, psycopg, requests, pytest"; }
pyc() { find "$1" -name '*.pyc' | wc -l; }

# Fill the caches (not timed).
for v in off uv; do wt_install "$v"; tc_install "$v"; done

# Which pip setting stops the compile step: count the .pyc files after the install.
for s in "X3A_NONE=1" "PIP_COMPILE=0" "PIP_NO_COMPILE=1" "PIP_NO_COMPILE=0"; do
  rm -rf "$WORK/chk"
  "$PY" -m venv "$WORK/chk"
  env "$s" "$WORK/chk/bin/pip" install -q --require-hashes -r "$REQ"
  note "verify pip_env $s site_pyc=$(pyc "$WORK/chk/lib")"
done

for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" off nocompile uv uv-compile); do
    t0=$(now_ms)
    timed "$E" "$v" wagtail_install_ms wt_install "$v"
    if [ "$r" -eq 1 ]; then note "verify $v wagtail_pyc_after_install=$(pyc "$WORK/v-$v/lib")"; fi
    timed "$E" "$v" wagtail_test_ms wt_test "$v" || tail -20 "$WORK/wt-$v.log"
    emit "$E" "$v" wagtail_total_ms $(($(now_ms) - t0))
    if [ "$r" -eq 1 ]; then note "verify $v wagtail_pyc_after_test=$(pyc "$WORK/v-$v/lib") tests=$(grep -E '^Ran [0-9]+ tests' "$WORK/wt-$v.log" | tr ' ' '_')"; fi
    t0=$(now_ms)
    timed "$E" "$v" tc_install_ms tc_install "$v"
    timed "$E" "$v" tc_import_ms tc_import "$v"
    emit "$E" "$v" tc_total_ms $(($(now_ms) - t0))
    if [ "$r" -eq 1 ]; then note "verify $v tc_pyc_after_import=$(pyc "$WORK/t-$v/lib")"; fi
  done
done
