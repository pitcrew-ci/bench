#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x-npm-env: npm ci without audit, fund, update notifier and progress.
# Variants: off (plain npm ci), quiet (NPM_CONFIG_AUDIT/FUND/UPDATE_NOTIFIER/PROGRESS=false),
# offline (quiet + NPM_CONFIG_PREFER_OFFLINE=true). The npm cache is full (warm) for
# the main metrics, as after a restore by setup-node. helmet also runs with an empty cache.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=x-npm-env
pn_facts
unset NPM_CONFIG_AUDIT NPM_CONFIG_FUND NPM_CONFIG_PROGRESS NPM_CONFIG_UPDATE_NOTIFIER NPM_CONFIG_PREFER_OFFLINE

fetch_pin nestjs/nest 1d4240ead2bfd5535ed7b16c62303db80cc0eeaa "$WORK/nest"
fetch_pin helmetjs/helmet 75f1a98ec3cf092cc985985efcc0479265c9fe32 "$WORK/helmet"
NEST_FLAGS=(--legacy-peer-deps)

venv() {
  case "$1" in
    off) echo "X3A_NONE=1" ;;
    quiet) echo "NPM_CONFIG_AUDIT=false NPM_CONFIG_FUND=false NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_PROGRESS=false" ;;
    offline) echo "NPM_CONFIG_AUDIT=false NPM_CONFIG_FUND=false NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_PROGRESS=false NPM_CONFIG_PREFER_OFFLINE=true" ;;
  esac
}

ci() {
  # ci <variant> <dir> [npm flags]
  local v="$1" d="$2"
  shift 2
  rm -rf "$d/node_modules"
  # shellcheck disable=SC2046
  (cd "$d" && env $(venv "$v") npm ci --loglevel=error "$@" >/dev/null)
}

# Fill the cache (not timed).
ci off "$WORK/nest" "${NEST_FLAGS[@]}"
ci off "$WORK/helmet"
note "packages nest=$(jq '.packages | length' "$WORK/nest/node_modules/.package-lock.json") helmet=$(jq '.packages | length' "$WORK/helmet/node_modules/.package-lock.json") npm_cache_mb=$(du -sm ~/.npm | cut -f1)"

# Check that each variant is active: the audit request and the config values.
for v in off quiet offline; do
  rm -rf "$WORK/helmet/node_modules"
  # shellcheck disable=SC2046
  log=$( (cd "$WORK/helmet" && env $(venv "$v") npm ci --loglevel=http 2>&1) || true)
  # shellcheck disable=SC2046
  cfg=$(cd "$WORK/helmet" && env $(venv "$v") npm config get audit fund progress prefer-offline | tr '\n' ',')
  note "verify $v audit_requests=$(grep -cE 'advisories|audits' <<<"$log" || true) http_lines=$(grep -c 'http fetch' <<<"$log" || true) config=$cfg"
  note "verify $v first_http=$(grep -m1 'http fetch' <<<"$log" | tr ' ' '_' || true)"
done

for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" off quiet offline); do
    timed "$E" "$v" nest_ci_ms ci "$v" "$WORK/nest" "${NEST_FLAGS[@]}"
    timed "$E" "$v" helmet_ci_ms ci "$v" "$WORK/helmet"
  done
  # helmet with an empty npm cache (network); prefer-offline means nothing here.
  for v in $(order "$r" off quiet); do
    mv ~/.npm "$WORK/npm-keep"
    timed "$E" "$v" helmet_cold_ci_ms ci "$v" "$WORK/helmet" || true
    rm -rf ~/.npm
    mv "$WORK/npm-keep" ~/.npm
  done
done
