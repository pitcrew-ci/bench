#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x5-pip-nocompile: PIP_COMPILE=0 against the default pip install. The compile of .pyc files
# moves from the install to the first import and the first test run, so each job total holds
# the install, the first import, a second import and the tests.
# Variants: off (pip install) and nocompile (PIP_COMPILE=0, and two quiet settings that are
# not related to the compile step). The wheel caches are full. Each round makes a new venv.
# Workloads (X_WL):
#   wagtail  editable install with the testing extra, first import (Django setup and the
#            admin URLs), second import, then a test subset on SQLite
#   tc       the pinned requirements of the bench cell d-tc-python, first import, second import
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=x5-pip-nocompile
PY="${X_PY:-python3}"
X_WL="${X_WL:-wagtail tc}"
pn_facts
unset PIP_COMPILE PIP_NO_COMPILE PYTHONDONTWRITEBYTECODE
WT_TESTS="${X_WT_TESTS:-wagtail.tests}"
REQ="$PN_DIR/../../cells/D/d-tc-python/requirements.txt"
if wl_on wagtail; then fetch_pin wagtail/wagtail bf14d6cb3fecb54a67d0602a8942f2e044b3c71b "$WORK/wagtail"; fi

venv_new() { rm -rf "$1" && "$PY" -m venv "$1"; }
inst() {
  # inst <variant> <venv> <pip args...>
  local v="$1" ve="$2"
  shift 2
  case "$v" in
    off) "$ve/bin/pip" install -q "$@" ;;
    nocompile) PIP_COMPILE=0 PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_PROGRESS_BAR=off "$ve/bin/pip" install -q "$@" ;;
  esac
}
pyc() { find "$1" -name '*.pyc' | wc -l; }

wt_install() { venv_new "$WORK/v-$1" && (cd "$WORK/wagtail" && inst "$1" "$WORK/v-$1" -e ".[testing]"); }
wt_import() { (cd "$WORK/wagtail" && DJANGO_SETTINGS_MODULE=wagtail.test.settings "$WORK/v-$1/bin/python" -c 'import django; django.setup(); import wagtail.admin.urls, wagtail.models'); }
wt_test() { (cd "$WORK/wagtail" && "$WORK/v-$1/bin/python" runtests.py --parallel=4 --noinput "$WT_TESTS" >"$WORK/wt-$1.log" 2>&1); }
tc_install() { venv_new "$WORK/t-$1" && inst "$1" "$WORK/t-$1" --require-hashes -r "$REQ"; }
tc_import() { "$WORK/t-$1/bin/python" -c "import testcontainers.postgres, pymongo, docker, psycopg, requests, pytest"; }

# Fill the wheel caches (not timed).
if wl_on wagtail; then wt_install off; fi
if wl_on tc; then tc_install off; fi

# Which pip setting stops the compile step: count the .pyc files after the install.
for s in "X5_NONE=1" "PIP_COMPILE=0"; do
  rm -rf "$WORK/chk"
  "$PY" -m venv "$WORK/chk"
  env "$s" "$WORK/chk/bin/pip" install -q --require-hashes -r "$REQ"
  note "verify pip_env $s site_pyc=$(pyc "$WORK/chk/lib")"
done

round_s=0
for r in $(seq 1 "$X_ROUNDS"); do
  t0=$(date +%s)
  for v in $(order "$r" off nocompile); do
    if wl_on wagtail; then
      s0=$(now_ms)
      timed "$E" "$v" wagtail_install_ms wt_install "$v"
      if [ "$r" -eq 1 ]; then note "verify $v wagtail_pyc_after_install=$(pyc "$WORK/v-$v/lib")"; fi
      timed "$E" "$v" wagtail_import1_ms wt_import "$v"
      timed "$E" "$v" wagtail_import2_ms wt_import "$v"
      emit "$E" "$v" wagtail_no_test_ms $(($(now_ms) - s0))
      timed "$E" "$v" wagtail_test_ms wt_test "$v" || tail -20 "$WORK/wt-$v.log"
      emit "$E" "$v" wagtail_total_ms $(($(now_ms) - s0))
      if [ "$r" -eq 1 ]; then note "verify $v wagtail_pyc_after_test=$(pyc "$WORK/v-$v/lib") tests=$(grep -E '^Ran [0-9]+ tests' "$WORK/wt-$v.log" | tr ' ' '_')"; fi
    fi
    if wl_on tc; then
      s0=$(now_ms)
      timed "$E" "$v" tc_install_ms tc_install "$v"
      timed "$E" "$v" tc_import1_ms tc_import "$v"
      timed "$E" "$v" tc_import2_ms tc_import "$v"
      emit "$E" "$v" tc_total_ms $(($(now_ms) - s0))
      if [ "$r" -eq 1 ]; then note "verify $v tc_pyc_after_import=$(pyc "$WORK/t-$v/lib")"; fi
    fi
  done
  round_s=$(($(date +%s) - t0))
  note "round $r done seconds=$round_s"
  more_rounds "$round_s" || {
    note "budget stop after round $r of $X_ROUNDS"
    break
  }
done
