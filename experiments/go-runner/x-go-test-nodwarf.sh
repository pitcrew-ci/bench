#!/usr/bin/env bash
# x-go-test-nodwarf: link the test programs without DWARF, and go test
# without vet.
# Workload: cli/cli v2.106.1 with a warm GOCACHE. Before each run, a new
# exported function goes into pkg/cmdutil, so all packages that import it
# compile and link again, as in a real pull request. The command is
# go test -run '^$' ./...: build, vet, link and start of each test program,
# without the test bodies, so the metric is the build part of go test.
#   off:    go test
#   w:      go test -ldflags=-w        (no DWARF)
#   sw:     go test -ldflags='-s -w'   (no DWARF, no symbol table)
#   vetoff: go test -vet=off
# Round 0 fills the cache for each variant and is not recorded.
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-go-test-nodwarf
export GOMODCACHE="$G_WORK/modcache" GOCACHE="$G_WORK/gocache" GOTOOLCHAIN=local
SRC="$G_WORK/cli"
fetch_src "$CLI_REPO" "$CLI_SHA" "$SRC"
cd "$SRC"
go mod download
note "workload $CLI_REPO@$CLI_SHA go test -run ^\$ ./... after a change in pkg/cmdutil"
note "verify importers_of_cmdutil=$(go list -deps -test -f '{{.ImportPath}} {{join .Imports " "}}' ./... 2>/dev/null | grep -c 'pkg/cmdutil' || true)"

flags() {
  case "$1" in
    off) ;;
    w) echo "-ldflags=-w" ;;
    sw) echo "-ldflags=-s -w" ;;
    vetoff) echo "-vet=off" ;;
  esac
}

run() {
  local v="$1" tag="$2" record="$3" t0 t1 f
  f=$(flags "$v")
  go_touch_pkg pkg/cmdutil "$tag"
  t0=$(now_ms)
  if [ -n "$f" ]; then
    go test "$f" -run '^$' ./... >"$G_WORK/t.log" 2>&1 || true
  else
    go test -run '^$' ./... >"$G_WORK/t.log" 2>&1 || true
  fi
  t1=$(now_ms)
  [ "$record" = 1 ] || return 0
  emit "$EXP" "$v" test_build_ms $((t1 - t0))
  emit "$EXP" "$v" fail_lines "$(grep -c '^FAIL' "$G_WORK/t.log" || true)"
}

for v in off w sw vetoff; do run "$v" "W$v" 0; done
r=0
for _ in $(seq 1 "$X_ROUNDS"); do
  r=$((r + 1))
  for v in off w sw vetoff; do run "$v" "R${r}$v" 1; done
done

# The share of the build in a full test run: one full run of each kind.
go_touch_pkg pkg/cmdutil FULL1
t0=$(now_ms); go test ./... >/dev/null 2>&1 || true
note "dilution off full_go_test_ms=$(($(now_ms) - t0))"

# Verify: the debug sections of one test program per variant.
for v in off w sw; do
  f=$(flags "$v")
  if [ -n "$f" ]; then go test "$f" -c -o "$G_WORK/pr-$v.test" ./pkg/cmd/pr/create
  else go test -c -o "$G_WORK/pr-$v.test" ./pkg/cmd/pr/create; fi
  note "verify $v debug_sections=$(readelf -S "$G_WORK/pr-$v.test" | grep -c '\.debug_' || true) symtab=$(readelf -S "$G_WORK/pr-$v.test" | grep -c ' \.symtab' || true) size_kb=$(($(stat -c %s "$G_WORK/pr-$v.test") / 1024))"
done
