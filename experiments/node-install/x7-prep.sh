#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# X7 prep: one job for each runner label and project. It makes the pnpm and bun lock files
# from the package-lock.json of the project, fills each cache from an empty state, checks
# that the project command passes with each install, and saves one cache entry for each
# shape. The run jobs of the same run restore these entries.
# Lock files: "pnpm import" makes pnpm-lock.yaml, and "bun pm migrate" makes bun.lock.
# A project with npm workspaces gets a pnpm-workspace.yaml with the same folders.
# Output: $LOCK_DIR (lock files, fair.env, nm-paths.txt) and cold_install_ms lines
# (the first install with an empty cache, from the registry, n = 1).
# Env: X_PROJECT (helmet, boiler or nest).
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
proj_set "$X_PROJECT"
pn_facts
note "facts runner_label=${X_RUNNER_LABEL:-local} project=$P_NAME"
tools_install
fetch_pin "$P_REPO" "$P_SHA" "$P"
rm -f "$LOCK_DIR"/*

# The lock files. A failed conversion is a record, not an error of the job.
pnpm_ok=1 bun_ok=1 pnpm_why=ok bun_why=ok
ws=$(jq -r '(.workspaces // []) | if type == "object" then .packages else . end | .[]' "$P/package.json")
if [ -n "$ws" ] && [ ! -f "$P/pnpm-workspace.yaml" ]; then
  { echo "packages:"; while read -r w; do echo "  - '$w'"; done <<<"$ws"; } >"$LOCK_DIR/pnpm-workspace.yaml"
  note "verify pnpm_workspace_yaml=made folders=$(tr '\n' ',' <<<"$ws")"
fi
# Each conversion reads package-lock.json only: the other new lock file is not in the folder.
if (cd "$P" && bun pm migrate >"$X_WORK/bun-migrate.log" 2>&1) && [ -f "$P/bun.lock" ]; then
  mv "$P/bun.lock" "$LOCK_DIR/"
else
  bun_ok=0 bun_why=migrate_failed
  tail -20 "$X_WORK/bun-migrate.log"
fi
if [ -f "$LOCK_DIR/pnpm-workspace.yaml" ]; then cp "$LOCK_DIR/pnpm-workspace.yaml" "$P/"; fi
if (cd "$P" && pnpm import >"$X_WORK/pnpm-import.log" 2>&1) && [ -f "$P/pnpm-lock.yaml" ]; then
  mv "$P/pnpm-lock.yaml" "$LOCK_DIR/"
  rm -f "$P/pnpm-workspace.yaml"
else
  pnpm_ok=0 pnpm_why=import_failed
  tail -20 "$X_WORK/pnpm-import.log"
fi
note "verify lock npm_packages=$(jq '.packages | length' "$P/package-lock.json") npm_sha=$(sha256sum "$P/package-lock.json" | cut -c1-16)"
if [ "$pnpm_ok" = 1 ]; then note "verify lock pnpm_sha=$(sha256sum "$LOCK_DIR/pnpm-lock.yaml" | cut -c1-16) pnpm_lines=$(wc -l <"$LOCK_DIR/pnpm-lock.yaml")"; fi
if [ "$bun_ok" = 1 ]; then note "verify lock bun_sha=$(sha256sum "$LOCK_DIR/bun.lock" | cut -c1-16) bun_lines=$(wc -l <"$LOCK_DIR/bun.lock")"; fi

# npm: the first install fills ~/.npm. Then the node_modules folders and the compile cache.
clean_state
timed "$E" npm cold_install_ms i_npm || { tail -30 "$X_WORK/npm.log"; exit 1; }
(cd "$P" && find . -name node_modules -type d -prune -not -path './node_modules/*' | sed 's|^\./||' | sort) >"$LOCK_DIR/nm-paths.txt"
note "verify nm_paths=$(tr '\n' ',' <"$LOCK_DIR/nm-paths.txt") npm_cache_mb=$(du -sm "$NPM_CACHE" | cut -f1)"
sha256sum "$P/package-lock.json" | cut -d' ' -f1 >"$P/node_modules/.x7-lock-hash"
mapfile -t NMP < <(nm_paths)
note "verify nm_mb=$(du -scm "${NMP[@]}" | tail -1 | cut -f1)"
# The saves come before the first project command, so no tool cache is in node_modules.
cache_save npm "$NPM_CACHE"
cache_save nm "${NMP[@]}"
# The first project command fills the compile cache, and shows that the command passes.
rm -rf "$NCC"
timed "$E" npm check_ms check_ncc || { tail -40 "$X_WORK/check.log"; exit 1; }
note "verify ncc_files=$(find "$NCC" -type f | wc -l) ncc_mb=$(du -sm "$NCC" | cut -f1)"
cache_save ncc "$NCC"

# pnpm and bun: the first install fills the store or the cache. The project command must pass.
if [ "$pnpm_ok" = 1 ]; then
  clean_state
  # A first try finds the dependencies with build scripts (pnpm stops with ERR_PNPM_IGNORED_BUILDS).
  if ! i_pnpm; then
    grep -oE 'Ignored build scripts: .*' "$X_WORK/pnpm.log" | head -1 | sed 's/^Ignored build scripts: //' |
      tr ',' '\n' | sed -E 's/^ *//; s/@[^@]+$//' | grep -v '^$' | paste -sd, - >"$LOCK_DIR/pnpm-allow.txt" || true
    note "verify pnpm allow_build=$(cat "$LOCK_DIR/pnpm-allow.txt")"
    clean_state
  fi
  if timed "$E" pnpm cold_install_ms i_pnpm; then
    if timed "$E" pnpm check_ms check; then
      note "verify pnpm store_mb=$(du -sm "$PNPM_STORE" | cut -f1)"
      cache_save pnpm "$PNPM_STORE"
    else
      pnpm_ok=0 pnpm_why=check_failed
      tail -30 "$X_WORK/check.log"
    fi
  else
    pnpm_ok=0 pnpm_why=install_failed
    tail -30 "$X_WORK/pnpm.log"
  fi
fi
if [ "$bun_ok" = 1 ]; then
  clean_state
  # A first install finds the blocked scripts. The timed install then runs them.
  if i_bun; then
    (cd "$P" && bun pm untrusted 2>/dev/null | grep -oE '^\./node_modules/\S+' | sed 's|^\./node_modules/||') >"$LOCK_DIR/bun-trust.txt" || true
    note "verify bun blocked=$(grep -oE 'Blocked [0-9]+ postinstall' "$X_WORK/bun.log" | tr -dc '0-9' || true) trust=$(paste -sd, "$LOCK_DIR/bun-trust.txt")"
  fi
  clean_state
  if timed "$E" bun cold_install_ms i_bun; then
    if timed "$E" bun check_ms check; then
      note "verify bun cache_mb=$(du -sm "$BUN_CACHE" | cut -f1)"
      cache_save bun "$BUN_CACHE"
    else
      bun_ok=0 bun_why=check_failed
      tail -30 "$X_WORK/check.log"
    fi
  else
    bun_ok=0 bun_why=install_failed
    tail -30 "$X_WORK/bun.log"
  fi
fi
printf 'PNPM_OK=%s\nBUN_OK=%s\n' "$pnpm_ok" "$bun_ok" >"$LOCK_DIR/fair.env"
note "verify fair pnpm=$pnpm_ok:$pnpm_why bun=$bun_ok:$bun_why"
