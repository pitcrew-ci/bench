#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# Shared helpers for the X5 re-runs. It reuses the helpers of the X3a experiments.
# Each measurement prints one line: exp <id> <variant> <metric>=<value>
# The lines also go to $X_OUT, and aggregate.py reads the files.

# shellcheck source=../py-node/lib.sh
source "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../py-node/lib.sh"
X_BUDGET_S="${X_BUDGET_S:-1500}"
LOOP_T0=$(date +%s)

# more_rounds <last_round_seconds> : true when one more round of the same length fits in
# the time budget of the round loop. The job has a time limit, so the loop stops early.
more_rounds() {
  local used=$(($(date +%s) - LOOP_T0))
  [ $((used + $1)) -le "$X_BUDGET_S" ]
}
