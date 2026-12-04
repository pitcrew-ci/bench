#!/usr/bin/env bash
# Download the census artifacts of the runs of the last N days.
# Usage: scripts/collect-census.sh DAYS [DEST]
set -euo pipefail

days=${1:?usage: collect-census.sh DAYS [DEST]}
dest=${2:-artifacts}
case $days in
  ''|*[!0-9]*) echo "collect-census: DAYS must be a number" >&2; exit 2 ;;
esac

since=$(date -u -d "$days days ago" +%Y-%m-%d)
ids=$(gh run list --workflow census.yml --status completed --created ">=$since" --limit 200 \
  --json databaseId,conclusion --jq '.[] | select(.conclusion != "cancelled") | .databaseId')

if [ -z "$ids" ]; then
  echo "collect-census: no census run since $since" >&2
  exit 1
fi

mkdir -p "$dest"
count=0
for id in $ids; do
  gh run download "$id" --dir "$dest/$id" --pattern 'census-*'
  count=$((count + 1))
done
echo "collect-census: downloaded $count runs into $dest"
