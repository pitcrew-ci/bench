#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# K5: npm quiet environment variables through GITHUB_ENV (pit undercut --npm-env).
# Variants: off (no variable) and quiet (the four variables that
# npm-env-apply.sh writes to GITHUB_ENV).
# The workflow runs npm-env-apply.sh in a step before this script, so the
# quiet variables reach this script through the real GITHUB_ENV file.
# Without them (a local run) the script calls the prototype itself.
# Workloads: npm ci of nest and helmet with a warm npm cache and with an
# empty one. One pnpm install (the effect is recorded only).
# Must be true: `npm audit` as a direct command prints its report the same
# way with and without the variables; a variable set by the user stays.
# Env: K5_NEST_COLD=0 skips the cold nest run.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=k5
kc_facts
W="$KC_WORK/k5"
mkdir -p "$W"
QUIET_VARS=(NPM_CONFIG_AUDIT NPM_CONFIG_FUND NPM_CONFIG_UPDATE_NOTIFIER NPM_CONFIG_PROGRESS)

# The quiet environment as the later step of a job sees it.
if [ -z "${NPM_CONFIG_AUDIT:-}" ]; then
  : >"$W/genv"
  "$KC_DIR/npm-env-apply.sh" quiet "$W/genv" >/dev/null
  # shellcheck disable=SC2046
  export $(cat "$W/genv")
  note "k5 propagation=local_file"
else
  note "k5 propagation=github_env"
fi
QUIET_ENV=()
for n in "${QUIET_VARS[@]}"; do QUIET_ENV+=("$n=${!n}"); done
note "k5 quiet_env=${QUIET_ENV[*]}"

# Check that a variable that the user set stays.
: >"$W/genv2"
# shellcheck disable=SC2016
(env NPM_CONFIG_FUND=true bash -c 'unset NPM_CONFIG_AUDIT NPM_CONFIG_UPDATE_NOTIFIER NPM_CONFIG_PROGRESS; "$0" quiet "$1"' "$KC_DIR/npm-env-apply.sh" "$W/genv2" >/dev/null)
if ! grep -q NPM_CONFIG_FUND "$W/genv2" && [ "$(wc -l <"$W/genv2")" = 3 ]; then emit "$E-user" quiet user_var_stays 1; else emit "$E-user" quiet user_var_stays 0; fi

run_env() {
  # run_env <variant> cmd... : the variables are removed for off and set for quiet.
  local v="$1"
  shift
  if [ "$v" = off ]; then env -u NPM_CONFIG_AUDIT -u NPM_CONFIG_FUND -u NPM_CONFIG_UPDATE_NOTIFIER -u NPM_CONFIG_PROGRESS "$@"
  else env "${QUIET_ENV[@]}" "$@"; fi
}

ci() {
  # ci <variant> <dir> [npm flags]
  local v="$1" d="$2"
  shift 2
  rm -rf "$d/node_modules"
  (cd "$d" && run_env "$v" npm ci --loglevel=error "$@" >/dev/null)
}

fetch_pin "$NEST_REPO" "$NEST_SHA" "$W/nest"
fetch_pin "$HELMET_REPO" "$HELMET_SHA" "$W/helmet"
NEST_FLAGS=(--legacy-peer-deps)
ci off "$W/nest" "${NEST_FLAGS[@]}"
ci off "$W/helmet"
note "packages nest=$(jq '.packages | length' "$W/nest/node_modules/.package-lock.json") helmet=$(jq '.packages | length' "$W/helmet/node_modules/.package-lock.json")"

# Verify that the variables act: audit requests and the config values.
for v in off quiet; do
  rm -rf "$W/helmet/node_modules"
  log=$( (cd "$W/helmet" && run_env "$v" npm ci --loglevel=http 2>&1) || true)
  cfg=$(cd "$W/helmet" && run_env "$v" npm config get audit fund progress update-notifier | tr '\n' ',')
  note "verify $v audit_requests=$(grep -cE 'advisories|audits' <<<"$log" || true) config=$cfg"
done

# Must be true: npm audit as a direct command.
(cd "$W/helmet" && ci off "$W/helmet" && run_env off npm audit >"$W/audit-off.txt" 2>&1; echo "$?" >"$W/audit-off.rc") || true
(cd "$W/helmet" && run_env quiet npm audit >"$W/audit-quiet.txt" 2>&1; echo "$?" >"$W/audit-quiet.rc") || true
note "verify audit_rc_off=$(cat "$W/audit-off.rc") audit_rc_quiet=$(cat "$W/audit-quiet.rc") audit_head_quiet=$(head -1 "$W/audit-quiet.txt" | tr ' ' '_')"
note "verify audit_diff=$(diff "$W/audit-off.txt" "$W/audit-quiet.txt" | head -12 | tr '\n' '|' | tr ' ' '_')"
if [ -s "$W/audit-quiet.txt" ] && diff -q "$W/audit-off.txt" "$W/audit-quiet.txt" >/dev/null && [ "$(cat "$W/audit-off.rc")" = "$(cat "$W/audit-quiet.rc")" ]; then
  emit "$E-audit" quiet audit_same_report 1
else
  emit "$E-audit" quiet audit_same_report 0
fi
# An install of the quiet variant prints no audit summary; the off variant does.
for v in off quiet; do
  rm -rf "$W/helmet/node_modules"
  out=$( (cd "$W/helmet" && run_env "$v" npm ci 2>&1) || true)
  emit "$E-log" "$v" summary_lines "$(grep -cE 'vulnerabilit|looking for funding|packages are looking' <<<"$out" || true)"
done

# pnpm: one project, the effect is recorded only.
npm install -g pnpm@10.33.4 >/dev/null 2>&1 || sudo npm install -g pnpm@10.33.4 >/dev/null
fetch_pin unjs/defu 82632b66f5914e9946edce300e10633a3d5c0cb7 "$W/defu"
note "facts pnpm=$(pnpm --version)"
pn() { rm -rf "$W/defu/node_modules"; (cd "$W/defu" && run_env "$1" pnpm install --frozen-lockfile >/dev/null 2>&1); }
pn off

for r in $(seq 1 "$X_ROUNDS"); do
  for v in $(order "$r" off quiet); do
    timed "$E-nest" "$v" warm_ci_ms ci "$v" "$W/nest" "${NEST_FLAGS[@]}"
    timed "$E-helmet" "$v" warm_ci_ms ci "$v" "$W/helmet"
    timed "$E-pnpm" "$v" warm_install_ms pn "$v" || true
  done
  # An empty npm cache (network).
  for v in $(order "$r" off quiet); do
    mv ~/.npm "$W/npm-keep"
    timed "$E-helmet" "$v" cold_ci_ms ci "$v" "$W/helmet" || true
    if [ "${K5_NEST_COLD:-1}" = 1 ]; then
      rm -rf ~/.npm
      timed "$E-nest" "$v" cold_ci_ms ci "$v" "$W/nest" "${NEST_FLAGS[@]}" || true
    fi
    rm -rf ~/.npm
    mv "$W/npm-keep" ~/.npm
  done
done
