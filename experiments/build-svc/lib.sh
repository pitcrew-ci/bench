# shellcheck shell=bash
# shellcheck disable=SC2034
# Shared helpers of the X3c build and service experiments. Source this file.
# The base helpers (emit, note, now_ms, docker_config ...) come from experiments/docker/lib.sh.
# Each measurement prints one line: exp <id> <variant> <metric>=<value>

B_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=experiments/docker/lib.sh
source "$B_DIR/../docker/lib.sh"
# shellcheck source=experiments/build-svc/pins.sh
source "$B_DIR/pins.sh"
B_WORK="${B_WORK:-${RUNNER_TEMP:-/tmp}/x3c}"
B_LOGS="${B_LOGS:-$B_WORK/logs}"
mkdir -p "$B_WORK" "$B_LOGS"
export B_DIR B_WORK B_LOGS

# fetch_git <url> <sha> <dir>: a shallow checkout of one commit.
fetch_git() {
  local url="$1" sha="$2" dir="$3"
  rm -rf "$dir"
  mkdir -p "$dir"
  git -C "$dir" init -q
  git -C "$dir" fetch -q --depth 1 "$url" "$sha"
  git -C "$dir" -c advice.detachedHead=false checkout -q FETCH_HEAD
}

# lock_image <name>: image@digest from images.lock.json.
lock_image() {
  # The finished experiments keep the images of their published records. The main
  # keys of images.lock.json moved to newer majors, so map the name to the old key.
  local n="$1"
  case "$n" in
    postgres) n=postgres17 ;; mysql) n=mysql84 ;; mariadb) n=mariadb11 ;; valkey) n=valkey8 ;;
    mongodb) n=mongodb8 ;; opensearch) n=opensearch2 ;; elasticsearch) n=elasticsearch8 ;;
  esac
  jq -r --arg n "$n" '.[$n] | .image + ":" + .tag + "@" + .digest' "$B_DIR/../../images.lock.json"
}

# superset_reqs <file>: the pinned Superset requirements without the editable local packages.
superset_reqs() {
  curl -fsSL --retry 3 "$PIN_SUPERSET_REQ" | grep -vE '^\s*-e ' >"$1"
}

# builder_create <name>: a docker-container builder (the default of docker/setup-buildx-action).
# The builder trusts the local registry on localhost:5000 (plain http).
builder_create() {
  local conf="$B_WORK/buildkitd.toml"
  printf '[registry."localhost:5000"]\n  http = true\n  insecure = true\n' >"$conf"
  docker buildx rm -f "$1" >/dev/null 2>&1 || true
  docker buildx create --name "$1" --driver docker-container --driver-opt network=host \
    --buildkitd-config "$conf" >/dev/null
  docker buildx inspect --bootstrap "$1" >/dev/null
}

builder_reset() {
  # Remove all build cache and cache mounts of a builder. The builder stays.
  docker buildx prune -af --builder "$1" >/dev/null 2>&1 || true
}

# timed <log> <command ...>: run a command, write its output to <log>,
# and set T_MS to the elapsed ms. Returns the exit code of the command.
T_MS=0
timed() {
  local log="$1" t0 rc=0
  shift
  t0=$(now_ms)
  "$@" >"$log" 2>&1 || rc=$?
  T_MS=$(($(now_ms) - t0))
  if [ "$rc" -ne 0 ]; then
    echo "command failed ($rc): $*" >&2
    tail -n 40 "$log" >&2
  fi
  return "$rc"
}

# plain_ms <log> <regex>: the sum of the durations (ms) of the BuildKit steps
# whose title matches <regex>, from a --progress=plain log.
plain_ms() {
  python3 "$B_DIR/plain.py" "$1" "$2"
}

registry_start() {
  # A local registry on port 5000 with empty storage.
  docker rm -f x3c-reg >/dev/null 2>&1 || true
  docker run -d --name x3c-reg -p 5000:5000 "$IMG_REGISTRY" >/dev/null
  for _ in $(seq 1 100); do
    curl -fs http://127.0.0.1:5000/v2/ >/dev/null && return 0
    sleep 0.1
  done
  echo "the registry did not start" >&2
  return 1
}

facts_x3() {
  runner_facts
  note "facts arch=$(uname -m)"
  note "facts host=$(uname -r | grep -oE 'azure|aws|gcp' || echo other)"
  note "facts buildx=$(docker buildx version 2>/dev/null | awk '{print $2}')"
  note "facts compose=$(docker compose version --short 2>/dev/null)"
  note "facts image_store=$(docker info -f '{{range .DriverStatus}}{{index . 0}}={{index . 1}};{{end}}' 2>/dev/null | tr ' ' '_')"
  note "facts disk_free_gb=$(df -BG --output=avail / | tail -1 | tr -d ' G')"
}

# prep_go <dir> <repo> <sha>: the Go source and all Go Dockerfiles in <dir>.
prep_go() {
  fetch_git "$2" "$3" "$1"
  cp "$B_DIR"/docker/Dockerfile.go* "$1"/
  printf '.git\nDockerfile*\n' >"$1/.dockerignore"
}

# prep_py <dir>: the Python service context in <dir>.
prep_py() {
  mkdir -p "$1/app"
  cp "$B_DIR/docker/Dockerfile.py" "$1/Dockerfile"
  superset_reqs "$1/requirements.txt"
  cat >"$1/app/main.py" <<'PY'
import pandas, pyarrow, sqlalchemy, flask  # noqa: E401,F401
print("x3c app ok", open("/app/stamp").read().strip())
PY
  echo 0 >"$1/app/stamp"
}

GO_ARGS=(--build-arg "GOLANG=$IMG_GOLANG" --build-arg "RUNTIME=$IMG_DEBIAN")
PY_ARGS=(--build-arg "PY=$IMG_PY")
