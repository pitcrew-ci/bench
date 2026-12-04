#!/usr/bin/env bash
# x-go-gc: a larger GC target for the Go compiler and linker.
# Workload: cold go build ./cmd/gh of cli/cli v2.106.1 (empty GOCACHE,
# warm GOMODCACHE).
#   off:     the defaults
#   gogc400: GOGC=400 GOMEMLIMIT=10GiB for the whole go command
#   toolgc:  GOFLAGS=-toolexec=<wrapper>; the wrapper sets GOGC=400 for
#            the compiler and the linker only
# Metrics: wall ms, user+sys CPU ms and peak RSS of the largest child.
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-go-gc
export GOMODCACHE="$G_WORK/modcache" GOCACHE="$G_WORK/gocache" GOTOOLCHAIN=local
SRC="$G_WORK/cli"
fetch_src "$CLI_REPO" "$CLI_SHA" "$SRC"
cd "$SRC"
go mod download
note "workload $CLI_REPO@$CLI_SHA go build ./cmd/gh cold"

WRAP="$G_WORK/toolgc"
printf '#!/bin/sh\nGOGC=400 exec "$@"\n' >"$WRAP"
chmod +x "$WRAP"

# with_env <variant> <command ...>: run the command with the variant env.
with_env() {
  local v="$1"; shift
  case "$v" in
    off) env -u GOGC -u GOMEMLIMIT "$@" ;;
    gogc400) env GOGC=400 GOMEMLIMIT=10GiB "$@" ;;
    toolgc) env GOFLAGS="-toolexec=$WRAP" "$@" ;;
  esac
}

build() {
  local v="$1" t0 t1 tf="$G_WORK/time.txt"
  go clean -cache
  rm -f gh
  t0=$(now_ms)
  with_env "$v" /usr/bin/time -o "$tf" -f '%U %S %M' go build -o gh ./cmd/gh
  t1=$(now_ms)
  [ "$REC" = 1 ] || return 0
  emit "$EXP" "$v" build_ms $((t1 - t0))
  emit "$EXP" "$v" cpu_ms "$(awk '{printf "%d", ($1 + $2) * 1000}' "$tf")"
  emit "$EXP" "$v" peak_rss_mb "$(awk '{printf "%d", $3 / 1024}' "$tf")"
}

# Round 0 warms the page cache and is not recorded.
REC=0
for v in off gogc400 toolgc; do build "$v"; done
REC=1
for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off gogc400 toolgc; do build "$v"; done
done

# Verify: the GC cycles of all processes in one cold build (gctrace lines).
for v in off gogc400 toolgc; do
  go clean -cache
  with_env "$v" env GODEBUG=gctrace=1 go build -o gh ./cmd/gh 2>"$G_WORK/gc-$v.log" || true
  note "verify $v gc_cycles=$(grep -c '^gc ' "$G_WORK/gc-$v.log" || true)"
done
