# shellcheck shell=bash
# Helpers of the suite R hooks. Source this file.
# Upstream facts come from cell.json ("upstream": repo, sha, license).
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
# The container ID and the host port of the variant under test.
svc_id() {
  local name
  name="BENCH_SVC_$(printf '%s' "$BENCH_VARIANT" | tr '[:lower:]-' '[:upper:]_')_ID"
  printf '%s' "${!name:-}"
}
svc_port() {
  local name
  name="BENCH_SVC_$(printf '%s' "$BENCH_VARIANT" | tr '[:lower:]-' '[:upper:]_')_PORT"
  printf '%s' "${!name:-}"
}
pause_all() {
  local name
  for name in $(compgen -e | grep -E '^BENCH_SVC_[A-Z_]+_ID$'); do
    docker pause "${!name}" >/dev/null
  done
}
