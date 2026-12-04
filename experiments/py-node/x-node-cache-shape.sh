#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x-node-cache-shape: what a Node job keeps in the GitHub cache.
# Variants: off (restore ~/.npm as setup-node does with cache: npm, then npm ci),
# nm (restore node_modules; no npm ci), nm-tmpfs (nm, with node_modules on a tmpfs).
# The cache service is the real one (the @actions/cache library). Each job saves one
# entry for each shape, then restores it in each round. Workload: nest (npm).
# Start it from actions/github-script; it needs ACTIONS_RUNTIME_TOKEN.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=x-node-cache-shape
pn_facts
: "${ACTIONS_RUNTIME_TOKEN:?start this script from actions/github-script}"
NEST="$WORK/nest"
fetch_pin nestjs/nest 1d4240ead2bfd5535ed7b16c62303db80cc0eeaa "$NEST"
note "facts cache_service_v2=${ACTIONS_CACHE_SERVICE_V2:-unset}"

npm install -q --prefix "$WORK/cachelib" --no-audit --no-fund @actions/cache@5.3.0 >/dev/null
export X_CACHE_MOD="$WORK/cachelib/node_modules/@actions/cache"
cachectl() { node "$PN_DIR/cache.cjs" "$@"; }
KEY="x3a-${GITHUB_RUN_ID:-0}-${GITHUB_RUN_ATTEMPT:-0}-${X_JOB:-0}-$(sha256sum "$NEST/package-lock.json" | cut -c1-16)"
NPM_DIR="$HOME/.npm"
NM="$NEST/node_modules"

npm_ci() { (cd "$NEST" && npm ci --legacy-peer-deps --loglevel=error >/dev/null); }
check() { (cd "$NEST" && node -e "require('typescript'); require('rxjs'); require('reflect-metadata')"); }
nm_umount() { if mountpoint -q "$NM"; then sudo umount "$NM"; fi; }

# The first install with an empty ~/.npm, and the save of each shape (a cache miss).
rm -rf "$NPM_DIR"
timed "$E" miss install_empty_cache_ms npm_ci
check
note "verify nm_files=$(find "$NM" -type f | wc -l) nm_mb=$(du -sm "$NM" | cut -f1) npm_cache_mb=$(du -sm "$NPM_DIR" | cut -f1)"
timed "$E" off save_ms cachectl save "$KEY-npm" "$NPM_DIR" | tee "$WORK/save-npm.log"
timed "$E" nm save_ms cachectl save "$KEY-nm" "$NM" | tee "$WORK/save-nm.log"
note "verify archive_bytes npm=$(grep -oE 'Sent [0-9]+ of [0-9]+ \(100' "$WORK/save-npm.log" | awk '{print $2}' | tail -1) nm=$(grep -oE 'Sent [0-9]+ of [0-9]+ \(100' "$WORK/save-nm.log" | awk '{print $2}' | tail -1)"

shape() {
  # shape <variant>: the restore, the install if needed, and the check. Emits the parts.
  local v="$1" t0
  nm_umount
  rm -rf "$NM" "$NPM_DIR"
  sync
  t0=$(now_ms)
  case "$v" in
    off)
      timed "$E" "$v" restore_ms cachectl restore "$KEY-npm" "$NPM_DIR" >/dev/null
      timed "$E" "$v" install_ms npm_ci
      ;;
    nm)
      timed "$E" "$v" restore_ms cachectl restore "$KEY-nm" "$NM" >/dev/null
      ;;
    nm-tmpfs)
      mkdir -p "$NM"
      sudo mount -t tmpfs -o "size=6g,uid=$(id -u),gid=$(id -g),mode=0755" tmpfs "$NM"
      timed "$E" "$v" restore_ms cachectl restore "$KEY-nm" "$NM" >/dev/null
      ;;
  esac
  timed "$E" "$v" check_ms check
  emit "$E" "$v" total_ms $(($(now_ms) - t0))
}

for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" off nm nm-tmpfs); do
    shape "$v"
  done
done
nm_umount
note "verify keys=$KEY-npm,$KEY-nm"
