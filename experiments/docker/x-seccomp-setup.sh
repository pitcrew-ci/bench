#!/usr/bin/env bash
# Make the nosync seccomp profile from the default profile of the Docker
# version on the runner, build the Go probe, and check that the filter
# returns 0 to the program.
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
ver=$(docker version --format '{{.Server.Version}}')
src="$RUNNER_TEMP/default.json"
if curl -fsSL -o "$src" "https://raw.githubusercontent.com/moby/moby/v$ver/profiles/seccomp/default.json"; then
  note "seccomp default_profile_source=moby/moby@v$ver"
else
  curl -fsSL -o "$src" "https://raw.githubusercontent.com/moby/profiles/main/seccomp/default.json"
  note "seccomp default_profile_source=moby/profiles@main"
fi
note "seccomp default_profile_sha256=$(sha256sum "$src" | cut -c1-64) arches=$(jq -c '[.archMap[]?.architecture]' "$src")"
python3 "$X_DIR/make-profile.py" "$src" "$RUNNER_TEMP/nosync.json"
(cd "$X_DIR/gofsync" && CGO_ENABLED=0 go build -o "$RUNNER_TEMP/gofsync" .)
# The probe calls fsync(999). The kernel says EBADF; the filter says 0.
plain=$(docker run --rm -v "$RUNNER_TEMP/gofsync:/gofsync:ro" alpine:3.25 /gofsync probe)
filtered=$(docker run --rm --security-opt "seccomp=$RUNNER_TEMP/nosync.json" \
  -v "$RUNNER_TEMP/gofsync:/gofsync:ro" alpine:3.25 /gofsync probe)
note "seccomp probe_off=$(echo "$plain" | tr ' ' ',')"
note "seccomp probe_nosync=$(echo "$filtered" | tr ' ' ',')"
case "$filtered" in
  "fsync_badfd=<nil> fdatasync_badfd=<nil>") ;;
  *) echo "the nosync filter does not return 0: $filtered" >&2; exit 1 ;;
esac
case "$plain" in
  *"bad file descriptor"*) ;;
  *) echo "the default profile gives an unexpected result: $plain" >&2; exit 1 ;;
esac
