#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x-py-interpreter-bolt: the same Python minor version from other builds.
# Variants: off (actions/setup-python 3.12, the hosted tool cache), ubuntu (/usr/bin/python3.12),
# pbs and pbs-v3 (python-build-standalone 3.12 install_only, x86_64 and x86_64_v3; these
# builds use PGO, LTO and, on x86_64 Linux, BOLT). The patch versions differ; see the notes.
# Workloads (X_WL): black-tests (the black test suite, pure Python, pytest -n auto) and
# mypy (the mypy self-check from the source tree at v2.4.1, pure Python, one process).
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=x-py-interpreter-bolt
X_WL="${X_WL:-black-tests mypy}"
unset PYTHONPATH
pn_facts
SRC="$WORK/black"
fetch_pin psf/black 258e7dbf348bc23cb70b8cdf693481c04634ebcc "$SRC"
MYPY_SRC="$WORK/mypy-src"
fetch_pin python/mypy ad02a35e623d105ab7340f75558716bc09f8242e "$MYPY_SRC" # v2.4.1

PBS_TAG=20261201
PBS_VER=3.12.16
pbs_get() {
  # pbs_get <arch> <dir>
  local f="cpython-$PBS_VER+$PBS_TAG-$1-unknown-linux-gnu-install_only.tar.gz"
  curl -fsSL -o "$WORK/$f" "https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG/$f"
  (cd "$WORK" && grep -F "  $f" SHA256SUMS | grep -c . >/dev/null && grep -F "  $f" SHA256SUMS | sha256sum -c - >/dev/null)
  mkdir -p "$2"
  tar -C "$2" -xzf "$WORK/$f"
}
curl -fsSL -o "$WORK/SHA256SUMS" "https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_TAG/SHA256SUMS"
pbs_get x86_64 "$WORK/pbs"
pbs_get x86_64_v3 "$WORK/pbs-v3"

declare -A PYS=(
  [off]="${X_PY_TOOL:?set X_PY_TOOL to the setup-python interpreter}"
  [ubuntu]=/usr/bin/python3.12
  [pbs]="$WORK/pbs/python/bin/python3.12"
  [pbs-v3]="$WORK/pbs-v3/python/bin/python3.12"
)
VARS=(off ubuntu pbs pbs-v3)

for v in "${VARS[@]}"; do
  py="${PYS[$v]}"
  ve="$WORK/ve-$v"
  "$py" -m venv "$ve"
  (cd "$SRC" && "$ve/bin/pip" install -q -e ".[d]" pytest==8.4.2 pytest-xdist==3.8.0)
  "$ve/bin/pip" install -q --no-binary mypy mypy==2.4.1
  # Facts that show the build: version, configure options, shared libpython, BOLT sections.
  ver=$("$ve/bin/python" -c 'import sys;print(sys.version.split()[0])')
  cfg=$("$py" -c 'import sysconfig as s;a=s.get_config_var("CONFIG_ARGS") or "";print(",".join(x for x in ("--enable-optimizations","--with-lto","--enable-shared","--enable-bolt") if x in a))')
  cfl=$("$py" -c 'import sysconfig as s;print("nosemint" if "-fno-semantic-interposition" in (s.get_config_var("PY_CFLAGS_NODIST") or "")+(s.get_config_var("PY_CFLAGS") or "") else "semint")')
  real=$(readlink -f "$py")
  lib=$(ldd "$real" | awk '/libpython/ {print $3}')
  bolt=0
  for f in "$real" $lib; do
    bolt=$((bolt + $(readelf -S "$f" 2>/dev/null | grep -c -i bolt || true)))
  done
  pure=$("$ve/bin/python" -c 'import black, mypy.build as b;print(black.__file__.endswith(".py") and b.__file__.endswith(".py"))')
  note "verify $v version=$ver config=$cfg cflags=$cfl libpython=${lib:-static} bolt_sections=$bolt pure_python=$pure"
done

w_black_tests() { (cd "$SRC" && "$1/bin/python" -m pytest tests --run-optional no_jupyter --numprocesses auto -p no:cacheprovider -q >"$WORK/black-$2.log" 2>&1); }
w_mypy() {
  # The mypy self-check (mypy_self_check.ini: 4 workers, sqlite cache) from the source tree,
  # with an empty cache directory. Parallel mode needs a cache, so /dev/null does not work.
  # The source tree is on sys.path first, so the checker is pure Python. Type errors are not
  # a failure; a blocking error is. Only a summary line with the count of checked files passes.
  rm -rf "$WORK/mypy-cache"
  (cd "$MYPY_SRC" && "$1/bin/python" -m mypy --config-file mypy_self_check.ini --cache-dir="$WORK/mypy-cache" -p mypy >"$WORK/mypy-$2.log" 2>&1) ||
    grep -qE '^(Success|Found .* errors? in .*)\(checked [0-9]+ source files\)' "$WORK/mypy-$2.log"
}

for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" "${VARS[@]}"); do
    if wl_on black-tests; then timed "$E" "$v" black_tests_ms w_black_tests "$WORK/ve-$v" "$v" || tail -5 "$WORK/black-$v.log"; fi
    if wl_on mypy; then timed "$E" "$v" mypy_ms w_mypy "$WORK/ve-$v" "$v" || true; fi
  done
done
for v in "${VARS[@]}"; do
  note "verify $v black=$(tail -1 "$WORK/black-$v.log" 2>/dev/null | tr ' ' '_') mypy=$(tail -1 "$WORK/mypy-$v.log" 2>/dev/null | tr ' ' '_')"
  grep -m2 -E 'error:' "$WORK/mypy-$v.log" 2>/dev/null | cut -c1-200 | tr ' ' '_' | sed "s/^/verify $v mypy_err=/" | while read -r l; do note "$l"; done
done
