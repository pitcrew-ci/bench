#!/usr/bin/env bash
# Download the raw artifacts of all windows of a campaign.
# Usage: scripts/collect.sh CAMPAIGN [DEST] [REPORT]
# A run of campaign.yml has the title "campaign <campaign> w<N>".
# DEST gets one folder for each run and one folder for each artifact: DEST/<run id>/<artifact name>/.
# REPORT (default collect.json) gets the counts and the conclusion of each run.
#
# A re-run of failed jobs makes more than one artifact with the same name in a run.
# `gh run download` keeps one of them, and we cannot select which. Thus this script lists the
# artifacts through the API, keeps the newest artifact of each name (bench.collect pick), and
# downloads only these artifacts by id.
set -euo pipefail

campaign=${1:?usage: collect.sh CAMPAIGN [DEST] [REPORT]}
dest=${2:-artifacts}
report=${3:-collect.json}
retry_delay=${COLLECT_RETRY_DELAY:-20}
root=$(cd "$(dirname "$0")/.." && pwd)

pycollect() {
  PYTHONPATH="$root" python3 -m bench.collect "$@"
}

list=$(gh run list --workflow campaign.yml --limit 100 --json databaseId,displayTitle,status,conclusion,attempt)
selected=$(CAMPAIGN="$campaign" python3 -c '
import json, os, sys
campaign = os.environ["CAMPAIGN"]
rows = json.load(sys.stdin)
for row in rows:
    title = row["displayTitle"]
    prefix = "campaign " + campaign + " w"
    if title.startswith(prefix) and title[len(prefix):].isdigit():
        print(row["databaseId"], row["status"], row["conclusion"] or "none", row.get("attempt", 1), title)
' <<< "$list")

if [ -z "$selected" ]; then
  echo "collect: no run of the campaign $campaign" >&2
  exit 1
fi

bad=0
while read -r id status conclusion _ title; do
  if [ "$status" != completed ]; then
    echo "collect: the run $id ($title) has the status $status, not completed" >&2
    bad=1
  elif [ "$conclusion" != success ]; then
    echo "collect: warning: the run $id ($title) has the conclusion $conclusion, not success" >&2
  fi
done <<< "$selected"
if [ "$bad" -ne 0 ]; then
  exit 1
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Download one artifact by id into a folder. Try 3 times, because the download can fail
# for a short time (for example HTTP 503).
fetch() {
  local aid=$1 folder=$2 try
  for try in 1 2 3; do
    if gh api "repos/{owner}/{repo}/actions/artifacts/$aid/zip" > "$work/a.zip"; then
      mkdir -p "$folder"
      unzip -q -o "$work/a.zip" -d "$folder"
      return 0
    fi
    if [ "$try" -lt 3 ]; then
      sleep "$retry_delay"
    fi
  done
  return 1
}

mkdir -p "$dest"
: > "$work/runs.jsonl"
total=0
while read -r id _ conclusion attempt title; do
  # The API lists the artifacts in pages. --paginate reads all pages.
  gh api --paginate "repos/{owner}/{repo}/actions/runs/$id/artifacts?per_page=100" \
    --jq '.artifacts[] | {id, name, created_at, expired}' > "$work/list.jsonl"
  pycollect pick "$work/list.jsonl" "$work/keep.txt" > "$work/counts.txt"
  read -r want unique superseded expired < "$work/counts.txt"
  if [ "$expired" -ne 0 ]; then
    echo "collect: the run $id has $expired expired bench artifacts of $unique" >&2
    exit 1
  fi
  while read -r aid name <&3; do
    if ! fetch "$aid" "$dest/$id/$name"; then
      echo "collect: cannot download the artifact $aid ($name) of the run $id" >&2
      exit 1
    fi
  done 3< "$work/keep.txt"
  # Each kept artifact has its own folder: $dest/$id/<artifact name>/.
  got=0
  if [ -d "$dest/$id" ]; then
    got=$(find "$dest/$id" -mindepth 1 -maxdepth 1 -type d | wc -l)
  fi
  if [ "$got" -ne "$unique" ]; then
    echo "collect: the run $id has $unique bench artifact names, but $got were downloaded" >&2
    exit 1
  fi
  echo "collect: the run $id: $got artifacts, $superseded superseded duplicates dropped"
  python3 -c '
import json, sys
keys = ("run_id", "title", "attempt", "conclusion", "bench_artifacts", "unique_names", "downloaded", "superseded")
row = dict(zip(keys, sys.argv[1:]))
for key in keys[4:] + ("attempt",):
    row[key] = int(row[key])
print(json.dumps(row))
' "$id" "$title" "$attempt" "$conclusion" "$want" "$unique" "$got" "$superseded" >> "$work/runs.jsonl"
  total=$((total + got))
done <<< "$selected"
pycollect report "$work/runs.jsonl" "$report"
echo "collect: downloaded $total artifacts of $(wc -l <<< "$selected") runs into $dest"
