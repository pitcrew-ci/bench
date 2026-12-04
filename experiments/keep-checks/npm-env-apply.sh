#!/usr/bin/env bash
# Prototype of `pit undercut --npm-env quiet|off` (decision 5a).
# Usage: npm-env-apply.sh quiet|off <env file>
# quiet: appends the four variables to the env file (GITHUB_ENV in a job).
#        A variable that the job environment already has is not written.
# off:   writes nothing.
set -euo pipefail
mode="$1" file="$2"
[ "$mode" = quiet ] || { echo "npm-env off: nothing written"; exit 0; }
for kv in NPM_CONFIG_AUDIT=false NPM_CONFIG_FUND=false NPM_CONFIG_UPDATE_NOTIFIER=false NPM_CONFIG_PROGRESS=false; do
  name="${kv%%=*}"
  if [ -n "${!name+x}" ]; then
    echo "npm-env: $name kept (set by the user)"
  else
    echo "$kv" >>"$file"
  fi
done
echo "npm-env quiet written"
