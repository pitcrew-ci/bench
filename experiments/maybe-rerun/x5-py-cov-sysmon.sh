#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x5-py-cov-sysmon: coverage.py with sys.monitoring (COVERAGE_CORE=sysmon) against the default
# core. Workload: the black test suite as its CI runs it
# (pytest tests --run-optional no_jupyter -n auto --cov).
# Workloads (X_WL), each with the variants off and sysmon:
#   py312-line   Python 3.12, line coverage (branch = false)
#   py313-line   Python 3.13, line coverage
#   py313-branch Python 3.13, branch coverage (branch = true, as the project sets it)
# The metric name holds the workload, for example py313_line_test_ms.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=x5-py-cov-sysmon
X_WL="${X_WL:-py312-line py313-line py313-branch}"
unset COVERAGE_CORE PYTHONPATH
pn_facts
SRC="$WORK/black"
fetch_pin psf/black 258e7dbf348bc23cb70b8cdf693481c04634ebcc "$SRC"
# pytest 8: pytest-cov 7.1 reads config.inicfg, which pytest 9 deprecates, and black makes warnings errors.
PKGS=(coverage==7.18.0 pytest==8.4.2 pytest-xdist==3.8.0 pytest-cov==7.1.0)

# Line coverage only: the coverage settings of the project without branch = true.
printf '[run]\nrelative_files = True\nbranch = False\n[report]\nomit =\n    src/blib2to3/*\n    tests/data/*\n    */site-packages/*\n    .tox/*\n' >"$WORK/line.rc"

run_v() {
  # run_v <venv> <workload> <variant> <log>
  local ve="$1" wl="$2" v="$3" log="$4"
  local args=(tests --run-optional no_jupyter --numprocesses auto -p no:cacheprovider -q --cov)
  local envs=(env -u COVERAGE_CORE)
  case "$wl" in *-line) args+=("--cov-config=$WORK/line.rc") ;; esac
  if [ "$v" = sysmon ]; then envs+=(COVERAGE_CORE=sysmon); fi
  (cd "$SRC" && rm -f .coverage .coverage.* && "${envs[@]}" "$ve/bin/python" -m pytest "${args[@]}" >"$log" 2>&1)
}

verify() {
  # verify <venv> <workload> <variant>: the core that coverage uses and the totals.
  local ve="$1" wl="$2" v="$3" core="" tot=none dbg="$WORK/dbg-$2-$3.txt"
  rm -f "$dbg"
  COVERAGE_DEBUG=sys COVERAGE_DEBUG_FILE="$dbg" run_v "$ve" "$wl" "$v" "$WORK/test-$wl-$v.log" || true
  core=$(grep -hoE '^ *core: *[A-Za-z]+' "$dbg" | awk '{print $2}' | sort | uniq -c | tr -s ' ' | tr ' ' '_' | paste -sd, - || true)
  tot=$(cd "$SRC" && "$ve/bin/python" -m coverage json -q -o - 2>/dev/null | jq -r '.totals | "lines=\(.covered_lines)/\(.num_statements)_branches=\(.covered_branches)/\(.num_branches)"' || echo none)
  note "verify $wl $v core=${core:-none} totals=${tot:-none} result=$(tail -1 "$WORK/test-$wl-$v.log" | tr ' ' '_')"
}

declare -A PYS=([py312]="${X_PY312:-python3.12}" [py313]="${X_PY313:-python3.13}")
for wl in $X_WL; do
  ver="${wl%%-*}"
  ve="$WORK/v-$ver"
  if [ ! -d "$ve" ]; then
    "${PYS[$ver]}" -m venv "$ve"
    (cd "$SRC" && "$ve/bin/pip" install -q -e ".[d]" "${PKGS[@]}")
    note "facts $ver=$("$ve/bin/python" -VV | tr ' ' '_')"
  fi
  for v in off sysmon; do verify "$ve" "$wl" "$v"; done
done

round_s=0
for r in $(seq 1 "$X_ROUNDS"); do
  t0=$(date +%s)
  for wl in $X_WL; do
    ver="${wl%%-*}"
    m="${wl//-/_}_test_ms"
    for v in $(order "$r" off sysmon); do
      timed "$E" "$v" "$m" run_v "$WORK/v-$ver" "$wl" "$v" "$WORK/test-$wl-$v.log" || tail -5 "$WORK/test-$wl-$v.log"
    done
  done
  round_s=$(($(date +%s) - t0))
  note "round $r done seconds=$round_s"
  more_rounds "$round_s" || {
    note "budget stop after round $r of $X_ROUNDS"
    break
  }
done
