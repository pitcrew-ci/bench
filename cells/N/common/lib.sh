# shellcheck shell=bash
# Helpers of the suite N hooks. Source this file.

# Print name@digest of an image of images.lock.json.
image_ref() {
  python3 - "$BENCH_CELL_DIR/../../../images.lock.json" "$1" <<'PY'
import json, sys
entry = json.load(open(sys.argv[1]))[sys.argv[2]]
print(entry["image"] + "@" + entry["digest"])
PY
}

upstream_value() {
  python3 - "$BENCH_CELL_DIR/cell.json" "$1" <<'PY'
import json, sys
print(json.load(open(sys.argv[1]))["upstream"][sys.argv[2]])
PY
}

# Fetch the project at its pin into $BENCH_WORK/src. No upstream file is copied into the bench repo.
fetch_src() {
  local repo sha
  repo=$(upstream_value repo)
  sha=$(upstream_value sha)
  rm -rf "$BENCH_WORK/src"
  mkdir -p "$BENCH_WORK/src"
  git -C "$BENCH_WORK/src" init -q
  git -C "$BENCH_WORK/src" fetch -q --depth 1 "https://github.com/$repo" "$sha"
  git -C "$BENCH_WORK/src" checkout -q FETCH_HEAD
}

# The data folder of the variant. The harness mounts a tmpfs on it for a tmpfs variant.
data_dir() {
  mkdir -p "$BENCH_WORK/data"
  find "$BENCH_WORK/data" -mindepth 1 -delete
}

# Run pit undercut with a private GITHUB_ENV and a private result folder.
# Arguments: the pit flags. Prints the pit output (stderr) and exports the JSON of the records in $PIT_JSON.
pit_private() {
  local dir="$BENCH_RUN_DIR/pit"
  rm -rf "$dir"
  mkdir -p "$dir"
  : > "$dir/env"
  GITHUB_ACTIONS=true GITHUB_ENV="$dir/env" PIT_DIR="$dir/results" RUNNER_ENVIRONMENT=github-hosted \
    pit undercut "$@" 2>&1 | tee "$dir/out.txt"
  PIT_JSON="$dir/records.json"
  PIT_DIR="$dir/results" pit export --format json --out "$PIT_JSON"
}

# Append a text block to the job summary when there is one.
note() {
  if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    printf '%s\n' "$*" >> "$GITHUB_STEP_SUMMARY"
  fi
  printf '%s\n' "$*" >&2
}
