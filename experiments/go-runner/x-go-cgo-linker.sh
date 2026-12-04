#!/usr/bin/env bash
# x-go-cgo-linker: a faster external linker for Go test programs that use
# cgo (mattn/go-sqlite3) or -race.
# Workload: gotify/server v3.1.1 (gorm + mattn/go-sqlite3) with a warm
# GOCACHE. Before each run, a new exported function goes into the model
# package, so the packages that import it compile and link again.
# Commands: go test -run '^$' ./...        (cgo_ms)
#           go test -race -run '^$' ./...  (race_ms)
#   off:  the default external linker of gcc (GNU ld.bfd)
#   lld:  -ldflags=-extldflags=-fuse-ld=lld
#   mold: -ldflags=-extldflags=-fuse-ld=mold
# Round 0 fills the cache for each variant and is not recorded.
set -euo pipefail
# shellcheck source=experiments/go-runner/lib.sh
source "$(dirname "$0")/lib.sh"
EXP=x-go-cgo-linker
export GOMODCACHE="$G_WORK/modcache" GOCACHE="$G_WORK/gocache" GOTOOLCHAIN=local CGO_ENABLED=1
SRC="$G_WORK/gotify"

need=""
command -v ld.lld >/dev/null || need="$need lld"
command -v mold >/dev/null || need="$need mold"
if [ -n "$need" ]; then
  # shellcheck disable=SC2086
  sudo apt-get install -y -qq $need >/dev/null
fi
note "facts ld.lld=$(ld.lld --version | head -1 | tr ' ' '_') mold=$(mold --version | tr ' ' '_') installed=${need:-none}"

fetch_src "$GOTIFY_REPO" "$GOTIFY_SHA" "$SRC"
cd "$SRC"
# The ui package embeds ui/build; the real CI builds the UI first.
mkdir -p ui/build && echo '<html></html>' >ui/build/index.html
go mod download
note "workload $GOTIFY_REPO@$GOTIFY_SHA go test [-race] -run ^\$ ./... after a change in model"

ldf() {
  case "$1" in
    off) echo "-ldflags=" ;;
    lld) echo "-ldflags=-extldflags=-fuse-ld=lld" ;;
    mold) echo "-ldflags=-extldflags=-fuse-ld=mold" ;;
  esac
}

run() {
  local v="$1" tag="$2" record="$3" t0 t1 f
  f=$(ldf "$v")
  go_touch_pkg model "${tag}c"
  t0=$(now_ms); go test "$f" -run '^$' ./... >"$G_WORK/c.log" 2>&1 || true; t1=$(now_ms)
  [ "$record" = 1 ] && emit "$EXP" "$v" cgo_ms $((t1 - t0))
  go_touch_pkg model "${tag}r"
  t0=$(now_ms); go test -race "$f" -run '^$' ./... >"$G_WORK/r.log" 2>&1 || true; t1=$(now_ms)
  [ "$record" = 1 ] && emit "$EXP" "$v" race_ms $((t1 - t0))
  [ "$record" = 1 ] && emit "$EXP" "$v" fail_lines "$(cat "$G_WORK/c.log" "$G_WORK/r.log" | grep -c '^FAIL' || true)"
  return 0
}

for v in off lld mold; do run "$v" "W$v" 0; done
r=0
for _ in $(seq 1 "$X_ROUNDS"); do
  r=$((r + 1))
  for v in off lld mold; do run "$v" "R${r}$v" 1; done
done

# Verify: external linking happens, and which linker wrote the program.
for v in off lld mold; do
  case "$v" in
    off) lf="-v" ;;
    *) lf="-v -extldflags=-fuse-ld=$v" ;;
  esac
  go test -ldflags="$lf" -c -o "$G_WORK/db-$v.test" ./database >"$G_WORK/v-$v.log" 2>&1 || true
  note "verify $v host_link=$(grep -c 'host link' "$G_WORK/v-$v.log" || true) comment=$(readelf -p .comment "$G_WORK/db-$v.test" 2>/dev/null | grep -oE 'LLD [0-9.]+|mold [0-9.]+|GNU ld[^]]*' | head -1 | tr ' ' '_')"
  go test -race -ldflags="$lf" -c -o "$G_WORK/api-$v.test" ./api >"$G_WORK/va-$v.log" 2>&1 || true
  note "verify race $v host_link=$(grep -c 'host link' "$G_WORK/va-$v.log" || true)"
done
