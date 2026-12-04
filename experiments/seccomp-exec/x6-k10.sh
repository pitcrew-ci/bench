#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# X6, checks K10a, K10b and K10c: a pure Go prototype of "pit undercut exec --seccomp".
# The prototype installs a seccomp filter (fsync, fdatasync, syncfs, sync, sync_file_range
# and msync return 0), sets no_new_privs when the kernel needs it, and runs a command.
# Parts (X_PARTS, a list):
#   a  K10a, gain: `go test` of a package with 2,000 x (write 4 KiB + fsync). Variants:
#      off, and filter (go test -exec "seccompexec --"). The filter reaches the test binary.
#   b  K10b, cost: a cold `go build` and an `npm ci` of two pinned public projects.
#      Variants: off, and filter (the whole command runs behind the prototype).
#   c  K10c, tree: git, a headless browser with its sandbox, sudo in two modes, and the
#      state of SPEC_ALLOW. A record, with a pass rule for git and the browser.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
X_PARTS="${X_PARTS:-a b c}"
part() { case " $X_PARTS " in *" $1 "*) return 0 ;; esac; return 1; }
pn_facts
note "facts runner_label=${X_RUNNER_LABEL:-unknown} arch=$(uname -m)"
build_proto

# The filter must reach a child and a grandchild. The off variant must return EBADF.
emit x-seccomp-exec-verify off zero_lines "$(probe_zero_lines off)"
emit x-seccomp-exec-verify filter zero_lines "$(probe_zero_lines filter)"
"$SE" -- true 2>&1 | sed 's/^/note record /' | tee -a "$X_OUT"

# ---- K10a ----
if part a; then
  E=x-seccomp-exec-gain
  PKG="$SE_DIR/../docker/fsyncpkg"
  cd "$PKG"
  go test -count=1 . >/dev/null # fill the build cache first (not timed)
  # The record and the count of the sync calls that the test makes, as a check of the filter.
  go test -count=1 -v -exec "$SE --" . 2>&1 | grep -E 'seccompexec: applied|^(ok|FAIL|--- )' | sed 's/^/note k10a-verify /' | tee -a "$X_OUT" || true
  run_variant() {
    local v="$1" d0 d1 t0 t1
    read -r -a d0 <<<"$(disk_counts)"
    t0=$(now_ms)
    if [ "$v" = filter ]; then go test -count=1 -exec "$SE --" . >/dev/null; else go test -count=1 . >/dev/null; fi
    t1=$(now_ms)
    read -r -a d1 <<<"$(disk_counts)"
    emit "$E" "$v" ms $((t1 - t0))
    emit "$E" "$v" flushes $((d1[1] - d0[1]))
    emit "$E" "$v" disk_writes $((d1[0] - d0[0]))
  }
  for r in $(seq 1 "$X_ROUNDS"); do
    for v in $(order "$r" off filter); do run_variant "$v"; done
  done
fi

# ---- K10b ----
if part b; then
  cd "$WORK"
  GO_SRC="$WORK/cli"
  fetch_pin cli/cli 9171e63e7e6028db976bd064d9f65ce62c93d2ff "$GO_SRC" # v2.106.1
  export GOTOOLCHAIN=local
  (cd "$GO_SRC" && go mod download)
  go_build() {
    # go_build <variant>: a cold build cache each time; the module cache stays.
    export GOCACHE="$WORK/gocache"
    rm -rf "$GOCACHE"
    if [ "$1" = filter ]; then
      (cd "$GO_SRC" && "$SE" -- go build -o "$WORK/gh-$1" ./cmd/gh) 2>/dev/null
    else
      (cd "$GO_SRC" && go build -o "$WORK/gh-$1" ./cmd/gh)
    fi
    [ -x "$WORK/gh-$1" ] && "$WORK/gh-$1" --version >/dev/null
  }
  NEST="$WORK/nest"
  fetch_pin nestjs/nest 1d4240ead2bfd5535ed7b16c62303db80cc0eeaa "$NEST"
  npm_ci() {
    # npm_ci <variant>: a new node_modules each time; the npm cache stays.
    rm -rf "$NEST/node_modules"
    if [ "$1" = filter ]; then
      (cd "$NEST" && "$SE" -- npm ci --legacy-peer-deps --loglevel=error >/dev/null) 2>/dev/null
    else
      (cd "$NEST" && npm ci --legacy-peer-deps --loglevel=error >/dev/null)
    fi
    (cd "$NEST" && node -e "require('typescript'); require('rxjs'); require('reflect-metadata')")
  }
  go_build off >/dev/null 2>&1 || true # fill the module cache and the linker cache (not timed)
  npm_ci off                          # fill the npm cache (not timed)
  b0=$(date +%s)
  for r in $(seq 1 "$X_ROUNDS"); do
    t0=$(date +%s)
    for v in $(order "$r" off filter); do
      timed x-seccomp-exec-gobuild "$v" ms go_build "$v"
      timed x-seccomp-exec-npmci "$v" ms npm_ci "$v"
    done
    last=$(($(date +%s) - t0))
    note "k10b round $r done seconds=$last"
    more_rounds "$b0" "$last" || {
      note "k10b budget stop after round $r of $X_ROUNDS"
      break
    }
  done
fi

# ---- K10c ----
if part c; then
  E=x-seccomp-exec-tree
  cd "$WORK"
  rm -rf k10c && mkdir k10c && cd k10c
  git_job() {
    rm -rf repo && git init -q repo && cd repo
    git config user.name bench && git config user.email bench@example.com
    echo hello >f && git add f && git commit -q -m one
    echo more >>f && git commit -q -a -m two
    git fsck --full 2>&1 && git gc -q
  }
  export -f git_job
  for v in off filter; do
    rc=0
    if [ "$v" = filter ]; then "$SE" -- bash -c git_job >git-$v.log 2>&1 || rc=$?; else bash -c git_job >git-$v.log 2>&1 || rc=$?; fi
    emit "$E" "$v" git_rc "$rc"
  done
  # A headless browser with its own sandbox (no --no-sandbox). The off run is the control.
  browser=""
  for b in google-chrome google-chrome-stable chromium-browser chromium chrome firefox; do
    if command -v "$b" >/dev/null; then browser="$b"; break; fi
  done
  # Firefox has its own sandbox too; it prints the page with --screenshot (the file is the proof).
  fx_run() { # fx_run <variant>
    local rc=0
    rm -f shot.png
    if [ "$1" = filter ]; then
      timeout 90 "$SE" -- "$browser" --headless --screenshot "$PWD/shot.png" "file://$PWD/page.html" >"br-$1.html" 2>"br-$1.err" || rc=$?
    else
      timeout 90 "$browser" --headless --screenshot "$PWD/shot.png" "file://$PWD/page.html" >"br-$1.html" 2>"br-$1.err" || rc=$?
    fi
    emit "$E" "$1" browser_rc "$rc"
    emit "$E" "$1" browser_marker "$([ -s shot.png ] && echo 1 || echo 0)"
  }
  if [ -z "$browser" ]; then
    note "k10c browser none-found"
  else
    note "k10c browser $browser $("$browser" --version 2>&1 | head -1 | tr ' ' '_')"
    printf '<!doctype html><title>x6</title><p id=m>x6-marker</p>\n' >page.html
    for v in off filter; do
      if [ "$browser" = firefox ]; then fx_run "$v"; continue; fi
      rc=0
      if [ "$v" = filter ]; then
        timeout 90 "$SE" -- "$browser" --headless=new --disable-gpu --dump-dom "file://$PWD/page.html" >br-$v.html 2>br-$v.err || rc=$?
      else
        timeout 90 "$browser" --headless=new --disable-gpu --dump-dom "file://$PWD/page.html" >br-$v.html 2>br-$v.err || rc=$?
      fi
      emit "$E" "$v" browser_rc "$rc"
      emit "$E" "$v" browser_marker "$(grep -c x6-marker br-$v.html || true)"
      grep -iE 'sandbox|seccomp|namespace|denied' br-$v.err | head -3 | tr ' ' '_' | sed "s/^/note k10c browser_err_$v /" || true
    done
  fi
  # sudo in the mode no_new_privs: the runner user runs the prototype. The text is a record.
  rc=0
  "$SE" -- sudo -n true >sudo-nnp.out 2>&1 || rc=$?
  emit "$E" filter-nnp sudo_rc "$rc"
  sed 's/^/note k10c sudo_nnp_text /' sudo-nnp.out | tee -a "$X_OUT"
  # sudo in the root mode: the prototype runs as root and does not set no_new_privs.
  rc=0
  # shellcheck disable=SC2024 # the file belongs to the runner user on purpose
  sudo -n -E env "PATH=$PATH" "$SE" --root -- sudo -n true >sudo-root.out 2>&1 || rc=$?
  emit "$E" filter-root sudo_rc "$rc"
  sed 's/^/note k10c sudo_root_text /' sudo-root.out | tee -a "$X_OUT"
  # SPEC_ALLOW: the record of each mode shows whether the kernel accepted the flag.
  "$SE" -- true 2>&1 | sed 's/^/note k10c record_nnp /' | tee -a "$X_OUT"
  sudo -n -E env "PATH=$PATH" "$SE" --root -- true 2>&1 | sed 's/^/note k10c record_root /' | tee -a "$X_OUT"
  "$SE" --no-spec-allow -- true 2>&1 | sed 's/^/note k10c record_nospec /' | tee -a "$X_OUT"
fi
