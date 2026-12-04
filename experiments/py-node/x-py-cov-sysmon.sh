#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x-py-cov-sysmon: coverage.py with sys.monitoring (COVERAGE_CORE=sysmon) and a larger
# GC threshold. Workload: the black test suite as its CI runs it
# (pytest tests --run-optional no_jupyter -n auto --cov; branch = true in its config).
# Workloads (X_WL): py312 and py314. Variants on py312:
#   nocov (no coverage), off (the default core, branch coverage as the project sets it),
#   sysmon (COVERAGE_CORE=sysmon, branch), off-line and sysmon-line (line coverage only),
#   sysmon-line-gc (sysmon-line + gc.set_threshold(50000, 20, 20) in sitecustomize).
# Variants on py314: off (the default core, branch) and ctrace (COVERAGE_CORE=ctrace, branch).
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=x-py-cov-sysmon
X_WL="${X_WL:-py312 py314}"
unset COVERAGE_CORE PYTHONPATH
pn_facts
SRC="$WORK/black"
fetch_pin psf/black 258e7dbf348bc23cb70b8cdf693481c04634ebcc "$SRC"
# pytest 8: pytest-cov 7.1 reads config.inicfg, which pytest 9 deprecates, and black makes warnings errors.
PKGS=(coverage==7.18.0 pytest==8.4.2 pytest-xdist==3.8.0 pytest-cov==7.1.0)

# Line coverage only: the coverage settings of the project without branch = true.
printf '[run]\nrelative_files = True\nbranch = False\n[report]\nomit =\n    src/blib2to3/*\n    tests/data/*\n    */site-packages/*\n    .tox/*\n' >"$WORK/line.rc"
mkdir -p "$WORK/gcsite"
printf 'import gc\ngc.set_threshold(50000, 20, 20)\n' >"$WORK/gcsite/sitecustomize.py"

mkvenv() {
  # mkvenv <python> <venv>
  rm -rf "$2"
  "$1" -m venv "$2"
  (cd "$SRC" && "$2/bin/pip" install -q -e ".[d]" "${PKGS[@]}")
}

run_v() {
  # run_v <venv> <variant> [extra pytest args]
  local ve="$1" v="$2"
  shift 2
  local args=(tests --run-optional no_jupyter --numprocesses auto -p no:cacheprovider -q)
  local envs=(env -u COVERAGE_CORE)
  case "$v" in
    nocov) ;;
    off) args+=(--cov) ;;
    sysmon) envs+=(COVERAGE_CORE=sysmon); args+=(--cov) ;;
    ctrace) envs+=(COVERAGE_CORE=ctrace); args+=(--cov) ;;
    off-line) args+=(--cov "--cov-config=$WORK/line.rc") ;;
    sysmon-line) envs+=(COVERAGE_CORE=sysmon); args+=(--cov "--cov-config=$WORK/line.rc") ;;
    sysmon-line-gc) envs+=(COVERAGE_CORE=sysmon "PYTHONPATH=$WORK/gcsite"); args+=(--cov "--cov-config=$WORK/line.rc") ;;
  esac
  (cd "$SRC" && rm -f .coverage .coverage.* && "${envs[@]}" "$ve/bin/python" -m pytest "${args[@]}" "$@" >"$WORK/test-$v.log" 2>&1)
}

verify() {
  # verify <venv> <variant>: the core that coverage uses, the totals, and the GC threshold.
  local ve="$1" v="$2" core tot gc
  rm -f "$WORK/dbg-$v.txt"
  if [ "$v" != nocov ]; then
    COVERAGE_DEBUG=sys COVERAGE_DEBUG_FILE="$WORK/dbg-$v.txt" run_v "$ve" "$v" || true
    core=$(grep -hoE '^ *core: *[A-Za-z]+' "$WORK/dbg-$v.txt" | awk '{print $2}' | sort | uniq -c | tr -s ' ' | tr ' ' '_' | paste -sd, - || true)
    run_v "$ve" "$v" || true
    tot=$(cd "$SRC" && "$ve/bin/python" -m coverage json -q -o - 2>/dev/null | jq -r '.totals | "lines=\(.covered_lines)/\(.num_statements)_branches=\(.covered_branches)/\(.num_branches)"' || echo none)
  fi
  gc=$(case "$v" in *gc) PYTHONPATH="$WORK/gcsite" "$ve/bin/python" -c 'import gc;print(gc.get_threshold())' ;; *) "$ve/bin/python" -c 'import gc;print(gc.get_threshold())' ;; esac | tr -d ' ')
  note "verify $v core=${core:-none} totals=${tot:-none} gc=$gc result=$(tail -1 "$WORK/test-$v.log" | tr ' ' '_')"
}

VARS312=(nocov off sysmon off-line sysmon-line sysmon-line-gc)
VARS314=(off ctrace)
if wl_on py312; then
  mkvenv "${X_PY312:-python3.12}" "$WORK/v312"
  note "facts py312=$("$WORK/v312/bin/python" -VV | tr ' ' '_')"
  for v in "${VARS312[@]}"; do verify "$WORK/v312" "$v"; done
fi
if wl_on py314; then
  mkvenv "${X_PY314:-python3.14}" "$WORK/v314"
  note "facts py314=$("$WORK/v314/bin/python" -VV | tr ' ' '_')"
  for v in "${VARS314[@]}"; do verify "$WORK/v314" "$v"; done
fi

for r in $(seq 1 "$X_ROUNDS"); do
  if wl_on py312; then
    for v in $(order "$r" "${VARS312[@]}"); do
      timed "$E" "$v" py312_test_ms run_v "$WORK/v312" "$v" || tail -5 "$WORK/test-$v.log"
    done
  fi
  if wl_on py314; then
    for v in $(order "$r" "${VARS314[@]}"); do
      timed "$E" "$v" py314_test_ms run_v "$WORK/v314" "$v" || tail -5 "$WORK/test-$v.log"
    done
  fi
done
