#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# Shared helpers of X7 (Node install and start speed).
# Each measurement prints one line: exp <id> <variant> <metric>=<value>
# The lines also go to $X_OUT, and aggregate.py reads the files.
# The scripts remove caches in $HOME. Run them on a disposable runner only.
# For a local test, set X7_LOCAL=1 and point HOME to an empty folder.

X_OUT="${X_OUT:-${RUNNER_TEMP:-/tmp}/x7-results.txt}"
X_WORK="${X_WORK:-${RUNNER_TEMP:-/tmp}/x7}"
# shellcheck source=../py-node/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../py-node/lib.sh"
X7_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [ "${GITHUB_ACTIONS:-}" != true ] && [ "${X7_LOCAL:-}" != 1 ]; then
  echo "x7: run on a GitHub runner, or set X7_LOCAL=1 with an empty HOME" >&2
  exit 2
fi

PNPM_VERSION=12.26.0
BUN_VERSION=1.4.5
NPM_CACHE="$HOME/.npm"
PNPM_STORE="$HOME/.x7-pnpm-store"
BUN_CACHE="$HOME/.bun/install/cache"
NCC="$X_WORK/ncc"
LOCK_DIR="${X7_LOCK_DIR:-$X_WORK/lock}"
export BUN_INSTALL_CACHE_DIR="$BUN_CACHE"
export CI=true
# A private temporary folder. Tools such as tsx keep caches in it, so each measurement
# empties it.
export TMPDIR="$X_WORK/tmp"
mkdir -p "$TMPDIR" "$LOCK_DIR"
unset NODE_COMPILE_CACHE NODE_DISABLE_COMPILE_CACHE
unset NPM_CONFIG_AUDIT NPM_CONFIG_FUND NPM_CONFIG_UPDATE_NOTIFIER NPM_CONFIG_PROGRESS NPM_CONFIG_LOGLEVEL

# shellcheck disable=SC2034 # The callers read the P_ variables and E.
# The three projects. P_CHECK is the test, typecheck or lint command of the project.
proj_set() {
  P_NAME="$1"
  P="$X_WORK/proj/$P_NAME"
  case "$P_NAME" in
    helmet)
      P_REPO=helmetjs/helmet P_SHA=75f1a98ec3cf092cc985985efcc0479265c9fe32
      P_NPM_FLAGS=() P_CHECK='npm test' ;;
    boiler)
      P_REPO=brocoders/nestjs-boilerplate P_SHA=9620f159eefe38f47747d02ab162852367c5472c
      P_NPM_FLAGS=() P_CHECK='node node_modules/eslint/bin/eslint.js "{src,apps,libs,test}/**/*.ts"' ;;
    nest)
      P_REPO=nestjs/nest P_SHA=1d4240ead2bfd5535ed7b16c62303db80cc0eeaa
      P_NPM_FLAGS=(--legacy-peer-deps) P_CHECK='node node_modules/typescript/bin/tsc -b packages' ;;
    *) echo "unknown project $P_NAME" >&2; return 2 ;;
  esac
  E="x7-$P_NAME"
}

# The pinned pnpm and bun, in a private prefix. The time is not measured.
tools_install() {
  npm install -q --prefix "$X_WORK/tools" --no-audit --no-fund \
    "pnpm@$PNPM_VERSION" "bun@$BUN_VERSION" >/dev/null
  export PATH="$X_WORK/tools/node_modules/.bin:$PATH"
  note "facts pnpm=$(pnpm --version) bun=$(bun --version)"
  npm install -q --prefix "$X_WORK/cachelib" --no-audit --no-fund @actions/cache@5.3.0 >/dev/null
  export X_CACHE_MOD="$X_WORK/cachelib/node_modules/@actions/cache"
}

# The cache key of one shape. All jobs of one run use the same entries.
ckey() {
  echo "x7-${GITHUB_RUN_ID:-0}-${X_RUNNER_LABEL:-local}-$P_NAME-$1-$(sha256sum "$P/package-lock.json" | cut -c1-16)"
}

# cache_save <shape> <path>... : save an entry with the @actions/cache library, as
# actions/cache does. In a local test, a tar.zst file in $X_WORK/localcache is the entry.
cache_save() {
  local k
  k=$(ckey "$1")
  shift
  if [ -n "${ACTIONS_RUNTIME_TOKEN:-}" ]; then
    node "$X7_DIR/../py-node/cache.cjs" save "$k" "$@" >"$X_WORK/save.log" 2>&1 || { cat "$X_WORK/save.log"; return 1; }
    grep -E 'saved id|Cache Size|already exists' "$X_WORK/save.log" || true
  else
    mkdir -p "$X_WORK/localcache"
    tar -C / -cf - "${@#/}" | zstd -q -T0 -o "$X_WORK/localcache/$k.tar.zst" -f
  fi
}

# cache_restore <shape> <path>... : restore an entry. Prints the archive size in bytes.
cache_restore() {
  local k
  k=$(ckey "$1")
  shift
  if [ -n "${ACTIONS_RUNTIME_TOKEN:-}" ]; then
    node "$X7_DIR/../py-node/cache.cjs" restore "$k" "$@" >"$X_WORK/restore.log" 2>&1 || { cat "$X_WORK/restore.log" >&2; return 1; }
    grep -oE '\([0-9]+ B\)' "$X_WORK/restore.log" | tr -dc '0-9' || echo 0
  else
    tar -C / -I zstd -xf "$X_WORK/localcache/$k.tar.zst"
    stat -c %s "$X_WORK/localcache/$k.tar.zst"
  fi
}

# The node_modules folders of the project (the root, and the folders of the workspaces).
nm_paths() {
  if [ -f "$LOCK_DIR/nm-paths.txt" ]; then
    sed "s|^|$P/|" "$LOCK_DIR/nm-paths.txt"
  else
    echo "$P/node_modules"
  fi
}

# The clean state before each measurement: no package cache, no node_modules, no build
# output, no compile cache, an empty temporary folder and an empty page cache.
clean_state() {
  rm -rf "$NPM_CACHE" "$PNPM_STORE" "$BUN_CACHE" "$NCC" "$HOME/.cache/pnpm" "$HOME/.local/share/pnpm"
  find "$TMPDIR" -mindepth 1 -delete 2>/dev/null || true
  git -C "$P" clean -ffdxq
  git -C "$P" checkout -q -- .
  sync
  if sudo -n true 2>/dev/null; then echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null; fi
}

# Install commands. Each writes its log to $X_WORK/<variant>.log.
i_npm() { (cd "$P" && npm ci "${P_NPM_FLAGS[@]}" >"$X_WORK/npm.log" 2>&1); }
i_npm_quiet() {
  (cd "$P" && NPM_CONFIG_AUDIT=false NPM_CONFIG_FUND=false NPM_CONFIG_UPDATE_NOTIFIER=false \
    NPM_CONFIG_PROGRESS=false NPM_CONFIG_LOGLEVEL=error npm ci "${P_NPM_FLAGS[@]}" >"$X_WORK/npm-quiet.log" 2>&1)
}
# The made lock files are in the project folder only for their own install. A project
# command such as "prettier --check ." must not see them.
locks_in() { local f; for f in "$@"; do if [ -f "$LOCK_DIR/$f" ]; then cp "$LOCK_DIR/$f" "$P/$f"; fi; done; }
locks_out() { (cd "$P" && rm -f "$@"); }
# npm runs the build scripts of dependencies. pnpm and bun do not by default. To run the same
# scripts, the prep job records the blocked packages: pnpm-allow.txt (names for --allow-build)
# and bun-trust.txt (a "bun pm trust --all" after the install). The time of the scripts is in
# install_ms.
i_pnpm() {
  local allow=()
  if [ -s "$LOCK_DIR/pnpm-allow.txt" ]; then allow=("--allow-build=$(cat "$LOCK_DIR/pnpm-allow.txt")"); fi
  locks_in pnpm-lock.yaml pnpm-workspace.yaml
  (cd "$P" && pnpm install --frozen-lockfile --store-dir "$PNPM_STORE" "${allow[@]}" >"$X_WORK/pnpm.log" 2>&1) || return 1
  locks_out pnpm-lock.yaml pnpm-workspace.yaml
}
i_bun() {
  locks_in bun.lock
  (cd "$P" && bun install --frozen-lockfile >"$X_WORK/bun.log" 2>&1) || return 1
  if [ -s "$LOCK_DIR/bun-trust.txt" ]; then (cd "$P" && bun pm trust --all >>"$X_WORK/bun.log" 2>&1) || return 1; fi
  locks_out bun.lock
}
# The no-op check of a restored node_modules: the lock file hash that the save wrote.
i_nm_check() { [ "$(cat "$P/node_modules/.x7-lock-hash" 2>/dev/null)" = "$(sha256sum "$P/package-lock.json" | cut -d' ' -f1)" ]; }
# The project command. It runs with node from the setup-node step for every variant.
check() { (cd "$P" && bash -c "$P_CHECK" >"$X_WORK/check.log" 2>&1); }
check_ncc() { (cd "$P" && NODE_COMPILE_CACHE="$NCC" bash -c "$P_CHECK" >"$X_WORK/check.log" 2>&1); }

# rotate <round> <item>... : the items, rotated left by (round - 1) places.
rotate() {
  local r="$1"
  shift
  local n=$# i
  local a=("$@")
  for ((i = 0; i < n; i++)); do echo "${a[$(((i + r - 1) % n))]}"; done
}
