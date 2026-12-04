#!/usr/bin/env bash
# x-go-testcache-mtime: does a fixed file time make the Go test cache hit
# after a new checkout?
# Workload: go test ./... of cli/cli v2.106.1 with a warm GOCACHE. Each run
# starts from a new extract of the tree at the same path, so each file has
# a new modification time, as after actions/checkout.
#   off:   the new times
#   fixed: all files and folders set to 2000-01-01 before the test
# Round 0 fills the cache for both variants and is not recorded.
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-go-testcache-mtime
export GOMODCACHE="$G_WORK/modcache" GOCACHE="$G_WORK/gocache" GOTOOLCHAIN=local GOFLAGS=-mod=mod
ORIGIN="$G_WORK/cli-origin"
SRC="$G_WORK/cli"

fetch_src "$CLI_REPO" "$CLI_SHA" "$ORIGIN"
(cd "$ORIGIN" && go mod download)
note "workload $CLI_REPO@$CLI_SHA go test ./..."

checkout() {
  rm -rf "$SRC"
  mkdir -p "$SRC"
  # -m: give each file the time of the extract, as a checkout does.
  git -C "$ORIGIN" archive HEAD | tar -xm -C "$SRC"
}

one_run() {
  local variant="$1" record="$2" t_touch=0 t0 t1 log="$G_WORK/test-$1.log"
  checkout
  sleep 2   # Go does not cache a result for files younger than 2 s anyway.
  if [ "$variant" = fixed ]; then
    t0=$(now_ms)
    find "$SRC" -exec touch -h -d '2000-01-01T00:00:00Z' {} +
    t_touch=$(($(now_ms) - t0))
  fi
  t0=$(now_ms)
  (cd "$SRC" && go test ./... >"$log" 2>&1) || true
  t1=$(now_ms)
  [ "$record" = 1 ] || return 0
  emit "$EXP" "$variant" test_ms $((t1 - t0))
  emit "$EXP" "$variant" touch_ms "$t_touch"
  emit "$EXP" "$variant" cached_pkgs "$(grep -c '^ok .*(cached)' "$log" || true)"
  emit "$EXP" "$variant" ok_pkgs "$(grep -c '^ok ' "$log" || true)"
  emit "$EXP" "$variant" fail_pkgs "$(grep -c '^FAIL' "$log" || true)"
}

for v in off fixed; do one_run "$v" 0; done
for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off fixed; do one_run "$v" 1; done
done

# Verify: the reasons for a miss in the off variant.
checkout
sleep 2
(cd "$SRC" && GODEBUG=gocachetest=1 go test ./... >"$G_WORK/why.log" 2>&1) || true
note "verify off_testcache_lines=$(grep -c 'testcache' "$G_WORK/why.log" || true)"
grep 'testcache' "$G_WORK/why.log" | grep -iE 'file|stat|env|chdir' | head -5 >"$G_WORK/why5" || true
while read -r l; do note "verify $(echo "$l" | tr ' ' '_' | cut -c1-200)"; done <"$G_WORK/why5"
