#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# Shared helpers for the X3a Python and Node experiments.
# Each measurement prints one line: exp <id> <variant> <metric>=<value>
# The lines also go to $X_OUT, and ../docker/summary.py reads that file.

X_OUT="${X_OUT:-${RUNNER_TEMP:-/tmp}/x3a-results.txt}"
# shellcheck source=../docker/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../docker/lib.sh"
PN_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${X_WORK:-${RUNNER_TEMP:-/tmp}/x3a}"
mkdir -p "$WORK"
export PN_DIR WORK

# Fetch a public project at a pinned commit into a directory.
fetch_pin() {
  local repo="$1" sha="$2" dir="$3"
  rm -rf "$dir"
  mkdir -p "$dir"
  git -C "$dir" init -q
  git -C "$dir" fetch -q --depth 1 "https://github.com/$repo" "$sha"
  git -C "$dir" checkout -q FETCH_HEAD
  note "pin $repo $sha"
}

# timed <exp> <variant> <metric> cmd... : emit the wall time in ms.
# A failed command gives a note with the exit code, and the time is not emitted.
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

# timed_rss <exp> <variant> <metric> cmd... : as timed, and emit <metric>_rss_kb
# (the peak RSS of the largest process, from GNU time). The command runs in a new
# bash, so a shell function in it must be exported with export -f.
timed_rss() {
  local e="$1" v="$2" m="$3" t0 rc=0 f="$WORK/time.$$"
  shift 3
  t0=$(now_ms)
  /usr/bin/time -f '%M' -o "$f" bash -c '"$@"' _ "$@" || rc=$?
  if [ "$rc" -ne 0 ]; then
    note "fail $e $v $m rc=$rc"
    return "$rc"
  fi
  emit "$e" "$v" "$m" $(($(now_ms) - t0))
  emit "$e" "$v" "${m%_ms}_rss_kb" "$(tail -1 "$f")"
}

# order <round> <variant>... : the variants, in reverse order on even rounds.
order() {
  local r="$1"
  shift
  if [ $((r % 2)) -eq 1 ]; then printf '%s\n' "$@"; else printf '%s\n' "$@" | tac; fi
}

# Facts of the runner. The host cloud comes from the DMI vendor and the kernel name.
pn_facts() {
  note "facts nproc=$(nproc)"
  note "facts mem_total_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)"
  note "facts kernel=$(uname -r)"
  note "facts sys_vendor=$(tr ' ' '_' </sys/class/dmi/id/sys_vendor 2>/dev/null || echo unknown)"
  note "facts cpu=$(awk -F': ' '/model name/ {print $2; exit}' /proc/cpuinfo | tr ' ' '_')"
  note "facts root_fs=$(findmnt -no FSTYPE / 2>/dev/null)"
  note "facts image=${ImageOS:-unknown}-${ImageVersion:-unknown}"
  if command -v node >/dev/null; then note "facts node=$(node --version) npm=$(npm --version)"; fi
  if command -v python3 >/dev/null; then note "facts python3=$(python3 --version 2>&1 | tr ' ' '_') path=$(command -v python3)"; fi
  note "facts gcc=$(gcc -dumpfullversion 2>/dev/null || echo none)"
}

# The variable part of the job name, for example "nest" in "x-node-semispace:nest".
X_WL="${X_WL:-}"
wl_on() {
  # wl_on <name> : true when the workload list is empty or holds <name>.
  [ -z "$X_WL" ] && return 0
  case " $X_WL " in *" $1 "*) return 0 ;; esac
  return 1
}
