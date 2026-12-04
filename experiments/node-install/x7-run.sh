#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# X7 run: one job measures one project on one runner label. Each round runs every variant
# once, in a rotating order. Each measurement starts from the clean state (see clean_state).
# Variants and the state of each number:
#   npm        restore ~/.npm (warm npm cache), npm ci, project command
#   npm-quiet  as npm, with audit, fund, update-notifier and progress off and loglevel=error
#   pnpm       restore the pnpm store (warm), pnpm install --frozen-lockfile, project command
#   bun        restore the bun cache (warm), bun install --frozen-lockfile, project command
#   nm         restore node_modules (a cache hit on the lock file hash), the no-op hash
#              check, project command
#   ncc-cold   node_modules restored before the clock starts; project command with
#              NODE_COMPILE_CACHE set to an empty folder
#   ncc-kept   as ncc-cold, and the compile cache folder of the prep job is restored
# Metrics: restore_ms, restore_bytes, install_ms, test_ms, total_ms (restore + install + test).
# Env: X_PROJECT, X_ROUNDS, X_BUDGET_S, X7_LOCK_DIR (the lock files of the prep job).
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
proj_set "$X_PROJECT"
X_BUDGET_S="${X_BUDGET_S:-2700}"
pn_facts
note "facts runner_label=${X_RUNNER_LABEL:-local} project=$P_NAME"
tools_install
fetch_pin "$P_REPO" "$P_SHA" "$P"
# shellcheck disable=SC1091
source "$LOCK_DIR/fair.env"
V=(npm npm-quiet)
if [ "$PNPM_OK" = 1 ]; then V+=(pnpm); fi
if [ "$BUN_OK" = 1 ]; then V+=(bun); fi
V+=(nm ncc-cold ncc-kept)
note "variants ${V[*]}"
mapfile -t NMP < <(nm_paths)

# restore <variant> <shape> <path>... : timed restore, and the archive size.
restore() {
  local v="$1" s="$2" t0 b
  shift 2
  t0=$(now_ms)
  b=$(cache_restore "$s" "$@") || { note "fail $E $v restore_ms"; return 1; }
  emit "$E" "$v" restore_ms $(($(now_ms) - t0))
  emit "$E" "$v" restore_bytes "$b"
}

measure() {
  local v="$1" t0
  clean_state
  case "$v" in
    ncc-cold | ncc-kept) cache_restore nm "${NMP[@]}" >/dev/null || { note "fail $E $v pre_restore"; return 0; } ;;
  esac
  t0=$(now_ms)
  case "$v" in
    npm) restore "$v" npm "$NPM_CACHE" && timed "$E" "$v" install_ms i_npm ;;
    npm-quiet) restore "$v" npm "$NPM_CACHE" && timed "$E" "$v" install_ms i_npm_quiet ;;
    pnpm) restore "$v" pnpm "$PNPM_STORE" && timed "$E" "$v" install_ms i_pnpm ;;
    bun) restore "$v" bun "$BUN_CACHE" && timed "$E" "$v" install_ms i_bun ;;
    nm) restore "$v" nm "${NMP[@]}" && timed "$E" "$v" install_ms i_nm_check ;;
    ncc-cold) true ;;
    ncc-kept) restore "$v" ncc "$NCC" ;;
  esac || { tail -20 "$X_WORK/$v.log" 2>/dev/null || true; return 0; }
  case "$v" in
    ncc-*) timed "$E" "$v" test_ms check_ncc ;;
    *) timed "$E" "$v" test_ms check ;;
  esac || { tail -30 "$X_WORK/check.log"; return 0; }
  emit "$E" "$v" total_ms $(($(now_ms) - t0))
}

T0=$(date +%s)
for r in $(seq 1 "$X_ROUNDS"); do
  t=$(date +%s)
  for v in $(rotate "$r" "${V[@]}"); do
    measure "$v"
  done
  round_s=$(($(date +%s) - t))
  note "round $r done seconds=$round_s"
  if [ $(($(date +%s) - T0 + round_s)) -gt "$X_BUDGET_S" ]; then
    note "budget stop after round $r of $X_ROUNDS"
    break
  fi
done
