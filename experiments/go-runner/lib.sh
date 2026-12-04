#!/usr/bin/env bash
# Shared helpers for the X3b experiments (Go, kernel, apt, runner label).
# It uses emit, note, now_ms and disk_counts from the X1 library.
# Each measurement prints one line: exp <id> <variant> <metric>=<value>

G_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export X_OUT="${X_OUT:-${RUNNER_TEMP:-/tmp}/x3b-results.txt}"
# shellcheck source=experiments/docker/lib.sh
source "$G_DIR/../docker/lib.sh"
G_WORK="${G_WORK:-${RUNNER_TEMP:-/tmp}/x3b}"
mkdir -p "$G_WORK"
export G_DIR G_WORK

# Pinned public workloads (used by the experiment scripts).
# shellcheck disable=SC2034
{
CLI_REPO=cli/cli
CLI_SHA=9171e63e7e6028db976bd064d9f65ce62c93d2ff      # v2.106.1
GOTIFY_REPO=gotify/server
GOTIFY_SHA=e6361caa512547052b1013dbf4544e6d7ff32604   # v3.1.1
HUGO_REPO=gohugoio/hugo
HUGO_SHA=e665d9eef946c8e6cd67356efff6013a3bb750b7     # the n-cpu-go pin
RG_REPO=BurntSushi/ripgrep
RG_SHA=669cb4c755db20b26c3af3d923c042ae224c7496       # the n-cpu-rust pin
}

# fetch_src <owner/repo> <sha> <dir> [depth]
fetch_src() {
  local repo="$1" sha="$2" dir="$3" depth="${4:-1}"
  rm -rf "$dir"
  git init -q "$dir"
  if [ "$depth" = full ]; then
    git -C "$dir" fetch -q "https://github.com/$repo" "$sha"
  else
    git -C "$dir" fetch -q --depth "$depth" "https://github.com/$repo" "$sha"
  fi
  git -C "$dir" checkout -q FETCH_HEAD
}

# ms <command ...>: run the command with its output in $G_WORK/last.log,
# print the elapsed ms. A failed command prints -1 and returns 1.
ms() {
  local t0 t1 rc=0
  t0=$(now_ms)
  "$@" >"$G_WORK/last.log" 2>&1 || rc=$?
  t1=$(now_ms)
  if [ "$rc" -ne 0 ]; then
    echo "command failed rc=$rc: $*" >&2
    tail -n 30 "$G_WORK/last.log" >&2
    echo -1
    return 1
  fi
  echo $((t1 - t0))
}

host_facts() {
  note "facts arch=$(uname -m) nproc=$(nproc) kernel=$(uname -r)"
  note "facts mem_total_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo) mem_avail_mb=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)"
  note "facts cpu=$(awk -F': ' '/model name/ {print $2; exit}' /proc/cpuinfo | tr ' ' '_')$(lscpu 2>/dev/null | awk -F': *' '/Model name/ {print $2; exit}' | tr ' ' '_')"
  note "facts threads_per_core=$(lscpu 2>/dev/null | awk -F': *' '/Thread\(s\) per core/ {print $2}')"
  note "facts sys_vendor=$(tr ' ' '_' </sys/class/dmi/id/sys_vendor 2>/dev/null) board=$(tr ' ' '_' </sys/class/dmi/id/board_vendor 2>/dev/null)"
  note "facts root_fs=$(findmnt -no FSTYPE,OPTIONS / | tr ' ' '_')"
  note "facts disks=$(lsblk -dno NAME,SIZE,ROTA | tr ' \n' '_,')"
  note "facts swap=$(swapon --noheadings --show=NAME,SIZE,TYPE 2>/dev/null | tr ' \n' '_,')"
  note "facts thp=$(tr ' ' '_' </sys/kernel/mm/transparent_hugepage/enabled)"
  if command -v go >/dev/null; then note "facts go=$(go version | awk '{print $3}')"; fi
  if command -v cargo >/dev/null; then note "facts cargo=$(cargo --version | tr ' ' '_')"; fi
  note "facts gcc=$(gcc -dumpfullversion 2>/dev/null) ld=$(ld --version 2>/dev/null | head -1 | tr ' ' '_')"
}

# Unique source change in a Go package: a new exported function. All
# packages that import it compile and link again, as in a real pull request.
go_touch_pkg() {
  local dir="$1" tag="$2" f="$1/xbench_touch.go" pkg
  if [ ! -f "$f" ]; then
    pkg=$(find "$dir" -maxdepth 1 -name '*.go' ! -name '*_test.go' -exec sed -n 's/^package \([a-z0-9_]*\).*/\1/p' {} + | head -1)
    echo "package $pkg" >"$f"
  fi
  printf '\n// XBench%s is a change for the X3b bench.\nfunc XBench%s() int { return %d }\n' \
    "$tag" "$tag" "$RANDOM" >>"$dir/xbench_touch.go"
}
