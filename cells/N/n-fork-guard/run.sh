#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
cat > "$BENCH_RUN_DIR/event.json" <<'JSON'
{"pull_request": {"head": {"repo": {"full_name": "someone/fork"}}}, "repository": {"full_name": "pitcrew-ci/bench"}}
JSON
export GITHUB_EVENT_NAME=pull_request GITHUB_EVENT_PATH="$BENCH_RUN_DIR/event.json"
pit_private --profile fast --nosync skip
