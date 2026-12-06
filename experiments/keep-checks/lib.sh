#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# Shared helpers for the X4 keep checks.
# Each measurement prints one line: exp <id> <variant> <metric>=<value>
# The lines also go to $X_OUT. agg.py reads the result files.
# emit, note, now_ms and wait_healthy come from the X1 library.

X_OUT="${X_OUT:-${RUNNER_TEMP:-/tmp}/kc-results.txt}"
# shellcheck source=../docker/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../docker/lib.sh"
KC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
KC_WORK="${KC_WORK:-${RUNNER_TEMP:-/tmp}/kc}"
mkdir -p "$KC_WORK"
export KC_DIR KC_WORK

# Pinned public workloads.
# shellcheck disable=SC2034
{
CLI_REPO=cli/cli
CLI_SHA=9171e63e7e6028db976bd064d9f65ce62c93d2ff        # v2.106.1
GOTIFY_REPO=gotify/server
GOTIFY_SHA=e6361caa512547052b1013dbf4544e6d7ff32604     # v3.1.1
NEST_REPO=nestjs/nest
NEST_SHA=1d4240ead2bfd5535ed7b16c62303db80cc0eeaa
HELMET_REPO=helmetjs/helmet
HELMET_SHA=75f1a98ec3cf092cc985985efcc0479265c9fe32
SUPERSET_REQ=https://raw.githubusercontent.com/apache/superset/c83fb2bb1dcfac41ac51bcebd82471f4a7180d18/requirements/base.txt
}

# fetch_pin <owner/repo> <sha> <dir>: a shallow checkout of one commit with
# a .git folder, as actions/checkout makes it (fetch depth 1).
fetch_pin() {
  local repo="$1" sha="$2" dir="$3"
  rm -rf "$dir"
  mkdir -p "$dir"
  git -C "$dir" init -q
  git -C "$dir" remote add origin "https://github.com/$repo"
  git -C "$dir" fetch -q --depth 1 origin "$sha"
  git -C "$dir" -c advice.detachedHead=false checkout -q FETCH_HEAD
}

# lock_image <name>: image:tag@digest from images.lock.json.
lock_image() {
  # The finished experiments keep the images of their published records. The main
  # keys of images.lock.json moved to newer majors, so map the name to the old key.
  local n="$1"
  case "$n" in
    postgres) n=postgres17 ;; mysql) n=mysql84 ;; mariadb) n=mariadb11 ;; valkey) n=valkey8 ;;
    mongodb) n=mongodb8 ;; opensearch) n=opensearch2 ;; elasticsearch) n=elasticsearch8 ;;
  esac
  jq -r --arg n "$n" '.[$n] | .image + ":" + .tag + "@" + .digest' "$KC_DIR/../../images.lock.json"
}

# timed <exp> <variant> <metric> cmd... : emit the wall time in ms.
# A failed command gives a note with the exit code and no time.
timed() {
  local e="$1" v="$2" m="$3" t0 rc=0
  shift 3
  t0=$(now_ms)
  "$@" || rc=$?
  if [ "$rc" -ne 0 ]; then
    note "fail $e $v $m rc=$rc"
    return "$rc"
  fi
  emit "$e" "$v" "$m" $(($(now_ms) - t0))
}

# order <round> <variant>... : the variants, reversed on even rounds.
order() {
  local r="$1"
  shift
  if [ $((r % 2)) -eq 1 ]; then printf '%s\n' "$@"; else printf '%s\n' "$@" | tac; fi
}

# The host cloud comes from the DMI vendor.
kc_facts() {
  note "facts arch=$(uname -m) nproc=$(nproc) kernel=$(uname -r)"
  note "facts mem_total_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)"
  note "facts sys_vendor=$(tr ' ' '_' </sys/class/dmi/id/sys_vendor 2>/dev/null || echo unknown)"
  note "facts cpu=$(awk -F': ' '/model name/ {print $2; exit}' /proc/cpuinfo | tr ' ' '_')$(lscpu 2>/dev/null | awk -F': *' '/Model name/ {print $2; exit}' | tr ' ' '_')"
  note "facts root_fs=$(findmnt -no FSTYPE / 2>/dev/null)"
  note "facts image=${ImageOS:-unknown}-${ImageVersion:-unknown}"
  command -v go >/dev/null && note "facts go=$(go version | awk '{print $3}')"
  command -v node >/dev/null && note "facts node=$(node --version) npm=$(npm --version)"
  note "facts git=$(git --version | tr ' ' '_')"
  if command -v docker >/dev/null; then
    note "facts docker=$(docker version --format '{{.Server.Version}}' 2>/dev/null) compose=$(docker compose version --short 2>/dev/null)"
  fi
  return 0
}
