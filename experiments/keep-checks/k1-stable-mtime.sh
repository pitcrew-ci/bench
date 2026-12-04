#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# K1: stable file times for the Go test cache (pit undercut stable-mtime).
# The step of pit is a prototype: mtime-blob.py. Variants:
#   off:   the new times of a new checkout
#   fixed: 2000-01-01 for each file, folder and link
#   blob:  2000-01-01 plus seconds from the git blob id; folders fixed
# Each variant has its own GOCACHE, as a restore of actions/cache gives it:
# the base cache is filled once, then copied, and round 0 fills the entries
# of each variant (not recorded). Each run starts from a new local clone of
# a pinned commit, so each file has a new time, as after actions/checkout.
# Metrics: test_ms, apply_ms (the pit step), status_ms (the first
# `git status` after the step), status_dirty, cached_pkgs, ok_pkgs, fail_pkgs.
# Must-be-true checks (mut_*): a test data file changes and keeps its size.
#   fixed gives a stale result (the documented risk), blob and off do not.
# Usage: k1-stable-mtime.sh [project ...]   (cli, gotify)
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
export GOMODCACHE="$KC_WORK/modcache" GOTOOLCHAIN=local GOFLAGS=-mod=mod
VARIANTS=(off fixed blob)
kc_facts

proj_load() {
  case "$1" in
    cli) P_REPO=$CLI_REPO P_SHA=$CLI_SHA ;;
    gotify) P_REPO=$GOTIFY_REPO P_SHA=$GOTIFY_SHA ;;
    *) echo "unknown project $1" >&2; return 1 ;;
  esac
  E="k1-$1"
  ORIGIN="$KC_WORK/origin-$1"
  SRC="$KC_WORK/src-$1"
}

checkout() {
  rm -rf "$SRC"
  git clone -q --no-hardlinks "$ORIGIN" "$SRC"
}

apply() {
  # apply <variant>: the prototype of the pit step. Prints nothing; sets APPLY_MS.
  local t0
  t0=$(now_ms)
  if [ "$1" != off ]; then
    python3 "$KC_DIR/mtime-blob.py" "$SRC" "$1" >"$KC_WORK/apply.out"
  fi
  APPLY_MS=$(($(now_ms) - t0))
}

one_run() {
  local v="$1" record="$2" t0 t1 st dirty log="$KC_WORK/test-$E-$1.log"
  export GOCACHE="$KC_WORK/gocache-$E-$v"
  checkout
  sleep 2   # Go does not cache a result for a file younger than 2 s.
  apply "$v"
  t0=$(now_ms)
  dirty=$(git -C "$SRC" status --porcelain | wc -l)
  st=$(($(now_ms) - t0))
  t0=$(now_ms)
  (cd "$SRC" && go test ./... >"$log" 2>&1) || true
  t1=$(now_ms)
  [ "$record" = 1 ] || return 0
  emit "$E" "$v" test_ms $((t1 - t0))
  emit "$E" "$v" apply_ms "$APPLY_MS"
  emit "$E" "$v" status_ms "$st"
  emit "$E" "$v" status_dirty "$dirty"
  emit "$E" "$v" cached_pkgs "$(grep -c '^ok .*(cached)' "$log" || true)"
  emit "$E" "$v" ok_pkgs "$(grep -c '^ok ' "$log" || true)"
  emit "$E" "$v" fail_pkgs "$(grep -c '^FAIL' "$log" || true)"
  emit "$E" "$v" total_ms $((APPLY_MS + t1 - t0))
}

# A test package that reads a data file. The data has the same size in both states.
add_probe() {
  local data="$1"
  mkdir -p "$SRC/xkcprobe"
  cat >"$SRC/xkcprobe/probe_test.go" <<'GO'
package xkcprobe

import (
	"os"
	"testing"
)

func TestData(t *testing.T) {
	b, err := os.ReadFile("data.txt")
	if err != nil {
		t.Fatal(err)
	}
	t.Logf("data=%s", b)
}
GO
  printf '%s\n' "$data" >"$SRC/xkcprobe/data.txt"
  git -C "$SRC" add xkcprobe
}

mutation() {
  local v="$1" out
  export GOCACHE="$KC_WORK/gocache-mut-$E-$v"
  rm -rf "$GOCACHE"
  checkout; add_probe AAAAAAAA; sleep 2; apply "$v"
  (cd "$SRC" && go test -v ./xkcprobe >"$KC_WORK/mut-a.log" 2>&1) || true
  checkout; add_probe BBBBBBBB; sleep 2; apply "$v"
  out=$(cd "$SRC" && go test -v ./xkcprobe 2>&1) || true
  emit "$E-mut" "$v" stale_result "$(grep -c 'data=AAAAAAAA' <<<"$out" || true)"
  emit "$E-mut" "$v" fresh_result "$(grep -c 'data=BBBBBBBB' <<<"$out" || true)"
  emit "$E-mut" "$v" cached_line "$(grep -c '(cached)' <<<"$out" || true)"
  rm -rf "$GOCACHE"
}

for p in "${@:-cli}"; do
  proj_load "$p"
  fetch_pin "$P_REPO" "$P_SHA" "$ORIGIN"
  (cd "$ORIGIN" && go mod download)
  note "workload $P_REPO@$P_SHA go test ./... project=$p"
  # Base cache: one cold run. Then a copy for each variant.
  export GOCACHE="$KC_WORK/gocache-base-$p"
  rm -rf "$GOCACHE"
  checkout
  t0=$(now_ms)
  (cd "$SRC" && go test ./... >"$KC_WORK/cold-$p.log" 2>&1) || true
  note "cold test_ms=$(($(now_ms) - t0)) project=$p ok=$(grep -c '^ok ' "$KC_WORK/cold-$p.log" || true) fail=$(grep -c '^FAIL' "$KC_WORK/cold-$p.log" || true)"
  for v in "${VARIANTS[@]}"; do
    rm -rf "$KC_WORK/gocache-$E-$v"
    cp -a "$KC_WORK/gocache-base-$p" "$KC_WORK/gocache-$E-$v"
  done
  rm -rf "$KC_WORK/gocache-base-$p"
  note "facts gocache_mb=$(du -sm "$KC_WORK/gocache-$E-off" | cut -f1)"
  for v in "${VARIANTS[@]}"; do one_run "$v" 0; done
  for r in $(seq 1 "$X_ROUNDS"); do
    for v in $(order "$r" "${VARIANTS[@]}"); do one_run "$v" 1; done
  done
  # git must see no change; the verify line shows what the step did.
  checkout; apply blob
  note "verify $p blob_step $(cat "$KC_WORK/apply.out") sample_mtime=$(stat -c %Y "$SRC/go.mod")"
  for v in "${VARIANTS[@]}"; do mutation "$v"; done
  for v in "${VARIANTS[@]}"; do rm -rf "$KC_WORK/gocache-$E-$v"; done
done
