#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# Shared helpers for X6. It reuses the helpers of the X3a experiments.
# Each measurement prints one line: exp <id> <variant> <metric>=<value>
# The lines also go to $X_OUT, and aggregate.py reads the files.

export X_OUT="${X_OUT:-${RUNNER_TEMP:-/tmp}/x6-results.txt}"
# shellcheck source=../py-node/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../py-node/lib.sh"
SE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BIN="$WORK/bin"
SE="$BIN/seccompexec"
PROBE="$BIN/probe"
X_BUDGET_S="${X_BUDGET_S:-900}"
export SE_DIR BIN SE PROBE

# build_proto: build the prototype and its probe, and run the unit test of the BPF program.
build_proto() {
  mkdir -p "$BIN"
  (cd "$SE_DIR/proto" && go vet ./... && go test -count=1 . && go build -o "$SE" . && go build -o "$PROBE" ./probe)
  note "facts go=$(go version | tr ' ' '_')"
  note "facts prototype_sha256=$(sha256sum "$SE" | cut -c1-16)"
}

# more_rounds <start_s> <last_round_s> : true when one more round of the same length fits in
# the time budget that started at <start_s>.
more_rounds() {
  [ $(($(date +%s) - $1 + $2)) -le "$X_BUDGET_S" ]
}

# probe_count <variant> : the number of lines of "probe grandchild" in which both calls
# return nil (the call returned 0). The variant "filter" runs the probe behind the prototype.
probe_zero_lines() {
  local out
  if [ "$1" = filter ]; then
    out=$("$SE" -- "$PROBE" grandchild 2>/dev/null)
  else
    out=$("$PROBE" grandchild)
  fi
  echo "$out" | grep -c 'fsync_badfd=<nil> fdatasync_badfd=<nil>' || true
}
