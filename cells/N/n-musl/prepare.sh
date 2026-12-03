#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
# Get the musl library with pit that runs in an Alpine container.
# The pit release is a static program. The gcompat package helps a local build that is not static.
ref=$(image_ref alpine)
docker pull -q "$ref" > /dev/null
rm -rf "$BENCH_WORK/musl"
mkdir -p "$BENCH_WORK/musl/rec"
: > "$BENCH_WORK/musl/env"
docker run --rm -u 0:0 -v "$(command -v pit):/usr/local/bin/pit:ro" -v "$BENCH_WORK/musl:/m" \
  -e HOME=/m -e XDG_CACHE_HOME=/m/cache -e GITHUB_ACTIONS=true -e GITHUB_ENV=/m/env -e PIT_DIR=/m/pit \
  -e RUNNER_ENVIRONMENT=github-hosted "$ref" \
  sh -c 'apk add -q gcompat > /dev/null 2>&1 || true; pit undercut --profile fast --nosync skip; chmod -R a+rwX /m'
path=$(sed -n 's/^LD_PRELOAD=//p' "$BENCH_WORK/musl/env")
case "$path" in
  /m/*musl*) ;;
  *) echo "pit chose no musl library: $path" >&2; exit 1 ;;
esac
echo "$path" > "$BENCH_WORK/musl/preload.txt"
