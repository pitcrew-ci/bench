#!/usr/bin/env bash
# Collect the K7 results of one run from the job logs.
# Usage: k7-collect.sh <run id> <out file> [repo]
# Needs gh with a token that can read the Actions logs of the repo.
set -euo pipefail
run="$1" out="$2" repo="${3:-${GITHUB_REPOSITORY:-pitcrew-ci/bench}}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
: >"$out"
ids=$(gh api --paginate "repos/$repo/actions/runs/$run/jobs?per_page=100&filter=latest" \
  --jq '.jobs[] | select(.name | startswith("k7 ")) | select(.conclusion == "success") | .id')
for id in $ids; do
  gh api --allow-escape-sequences "repos/$repo/actions/jobs/$id/logs" >"$tmp/$id.log" 2>/dev/null || continue
  python3 "$(dirname "$0")/k7-collect.py" "$tmp/$id.log" >>"$out" || true
done
echo "k7 lines: $(wc -l <"$out")"
