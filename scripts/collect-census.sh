#!/usr/bin/env bash
# Download the census artifacts of the runs of the last N days.
# Usage: scripts/collect-census.sh DAYS [DEST]
#
# The script uses each completed run. It does not drop a run by its conclusion:
# a cancelled run can hold good artifacts. For each run it writes DEST/<run id>/run.json
# with the UTC date of the run creation. bench census-day puts the run in the record of that date.
# A run with no census artifact (the artifacts expired, or each job failed before the upload)
# gets a log line and a count. The script then continues with the next run.
# Each other download error (for example a network error) stops the script with the gh text.
set -euo pipefail

days=${1:?usage: collect-census.sh DAYS [DEST]}
dest=${2:-artifacts}
case $days in
  ''|*[!0-9]*) echo "collect-census: DAYS must be a number" >&2; exit 2 ;;
esac

since=$(date -u -d "$days days ago" +%Y-%m-%d)
list=$(gh run list --workflow census.yml --status completed --created ">=$since" --limit 200 \
  --json databaseId,createdAt)
runs=$(printf '%s' "$list" | python3 -I -c '
import json, sys
for run in json.load(sys.stdin):
    print(run["databaseId"], str(run["createdAt"])[:10])
')

if [ -z "$runs" ]; then
  echo "collect-census: no census run since $since" >&2
  exit 1
fi

mkdir -p "$dest"
count=0
empty=0
while read -r id created; do
  case $id in
    ''|*[!0-9]*) echo "collect-census: a run ID is not a number" >&2; exit 2 ;;
  esac
  case $created in
    [0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]) ;;
    *) echo "collect-census: run $id has no creation date" >&2; exit 2 ;;
  esac
  mkdir -p "$dest/$id"
  printf '{"schema": "pitcrew.census-run/v1", "run_id": "%s", "created": "%s"}\n' "$id" "$created" \
    > "$dest/$id/run.json"
  if error=$(gh run download "$id" --dir "$dest/$id" --pattern 'census-*' 2>&1); then
    count=$((count + 1))
  else
    case $error in
      *"no artifact matches any of the names or patterns provided"*|*"no valid artifacts found to download"*)
        echo "collect-census: run $id has no census artifact; skipped" >&2
        empty=$((empty + 1))
        ;;
      *)
        # A network error or a rate limit is not a missing artifact. Stop, so that
        # no run gets a wrong "no artifact" status.
        echo "collect-census: the download of run $id failed: $error" >&2
        exit 1
        ;;
    esac
  fi
done <<< "$runs"
echo "collect-census: $count runs with artifacts, $empty runs with no artifact, into $dest"
