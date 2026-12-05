#!/usr/bin/env bash
# Download the raw artifacts of all windows of a campaign.
# Usage: scripts/collect.sh CAMPAIGN [DEST]
# A run of campaign.yml has the title "campaign <campaign> w<N>".
set -euo pipefail

campaign=${1:?usage: collect.sh CAMPAIGN [DEST]}
dest=${2:-artifacts}

list=$(gh run list --workflow campaign.yml --limit 100 --json databaseId,displayTitle,status,conclusion)
selected=$(CAMPAIGN="$campaign" python3 -c '
import json, os, sys
campaign = os.environ["CAMPAIGN"]
rows = json.load(sys.stdin)
for row in rows:
    title = row["displayTitle"]
    prefix = "campaign " + campaign + " w"
    if title.startswith(prefix) and title[len(prefix):].isdigit():
        print(row["databaseId"], row["status"], title)
' <<< "$list")

if [ -z "$selected" ]; then
  echo "collect: no run of the campaign $campaign" >&2
  exit 1
fi

bad=0
while read -r id status title; do
  if [ "$status" != completed ]; then
    echo "collect: the run $id ($title) has the status $status, not completed" >&2
    bad=1
  fi
done <<< "$selected"
if [ "$bad" -ne 0 ]; then
  exit 1
fi

mkdir -p "$dest"
total=0
while read -r id _; do
  # The API lists the artifacts in pages. --paginate reads all pages.
  listed=$(gh api --paginate "repos/{owner}/{repo}/actions/runs/$id/artifacts?per_page=100" \
    --jq '.artifacts[] | select(.name | startswith("bench-")) | .expired')
  want=$(grep -c . <<< "$listed" || true)
  expired=$(grep -c '^true$' <<< "$listed" || true)
  if [ "$expired" -ne 0 ]; then
    echo "collect: the run $id has $expired expired bench artifacts of $want" >&2
    exit 1
  fi
  gh run download "$id" --dir "$dest/$id" --pattern 'bench-*'
  # gh run download puts each artifact into its own folder: $dest/$id/<artifact name>/.
  got=$(find "$dest/$id" -mindepth 1 -maxdepth 1 -type d | wc -l)
  if [ "$got" -ne "$want" ]; then
    echo "collect: the run $id has $want bench artifacts, but $got were downloaded" >&2
    exit 1
  fi
  echo "collect: the run $id: $got artifacts"
  total=$((total + got))
done <<< "$selected"
echo "collect: downloaded $total artifacts of $(wc -l <<< "$selected") runs into $dest"
