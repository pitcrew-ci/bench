#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# Shared setup of the Node workloads: nest (npm, tsc -b, vitest) and typeorm 0.3.27
# (npm, tsc, eslint with type-checked rules). Source this file after lib.sh.
NEST="$WORK/nest"
TYPEORM="$WORK/typeorm"

node_prep() {
  local q=(env NPM_CONFIG_AUDIT=false NPM_CONFIG_FUND=false NPM_CONFIG_PROGRESS=false)
  if wl_on nest-build || wl_on nest-test || wl_on starts; then
    fetch_pin nestjs/nest 1d4240ead2bfd5535ed7b16c62303db80cc0eeaa "$NEST"
    (cd "$NEST" && "${q[@]}" npm ci --legacy-peer-deps --loglevel=error >/dev/null)
  fi
  if wl_on typeorm-tsc || wl_on typeorm-lint || wl_on starts; then
    fetch_pin typeorm/typeorm 9ea8577f42311e970e7b7078a1eb636f13af0107 "$TYPEORM"
    # --ignore-scripts: an old native dev dependency (better-sqlite3) does not build on Node 22.
    (cd "$TYPEORM" && "${q[@]}" npm ci --ignore-scripts --loglevel=error >/dev/null)
  fi
}

# The workloads. Each runs in its project folder. The output goes to $WORK/<name>.log.
# pre_<name> runs before each timed run, and is not timed.
pre_nest_build() { (cd "$NEST" && node node_modules/typescript/bin/tsc -b --clean packages); }
w_nest_build() { (cd "$NEST" && node node_modules/typescript/bin/tsc -b packages >"$WORK/nest-build.log" 2>&1); }
w_nest_test() { (cd "$NEST" && node node_modules/vitest/vitest.mjs run >"$WORK/nest-test.log" 2>&1); }
w_typeorm_tsc() { (cd "$TYPEORM" && node node_modules/typescript/bin/tsc --noEmit -p tsconfig.json >"$WORK/typeorm-tsc.log" 2>&1); }
w_typeorm_lint() { (cd "$TYPEORM" && node node_modules/eslint/bin/eslint.js src >"$WORK/typeorm-lint.log" 2>&1); }
w_starts() {
  for _ in 1 2 3 4 5 6 7 8 9 10; do
    (cd "$TYPEORM" && node node_modules/typescript/bin/tsc --version && node node_modules/eslint/bin/eslint.js --version) >/dev/null
  done
}
pre() { if declare -F "pre_${1//-/_}" >/dev/null; then "pre_${1//-/_}"; fi; }
fn() { echo "w_${1//-/_}"; }
export NEST TYPEORM
export -f w_starts w_nest_build w_nest_test w_typeorm_tsc w_typeorm_lint
