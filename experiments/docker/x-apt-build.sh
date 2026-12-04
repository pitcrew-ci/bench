#!/usr/bin/env bash
# x-apt-build: docker build (BuildKit) of a Dockerfile with apt-get install
# of about 20 packages. No build cache between runs (--no-cache and a prune).
# The base image ubuntu:24.04 is pulled before the timer starts.
# build_ms is the whole build. install_ms is the apt-get install step only
# (the packages are downloaded first), so the network does not add noise.
#   off:      the plain Dockerfile
#   unsafeio: echo force-unsafe-io > /etc/dpkg/dpkg.cfg.d/unsafe first
#   tmpfs:    the plain Dockerfile, Docker data-root on a 6 GiB tmpfs
# Usage: x-apt-build.sh <unsafeio|tmpfs>   (one variant against off)
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
X="$1"
EXP="x-apt-build-$X"

build_round() {
  local variant="$1" arg=0 t0 t1
  if [ "$variant" = tmpfs ]; then dataroot_tmpfs_on; else dataroot_tmpfs_off; fi
  [ "$variant" = unsafeio ] && arg=1
  docker builder prune -af >/dev/null 2>&1 || true
  docker pull -q ubuntu:24.04 >/dev/null
  t0=$(now_ms)
  docker build -q --no-cache --build-arg "UNSAFE_IO=$arg" -t x1-apt \
    -f "$X_DIR/Dockerfile.apt" "$X_DIR" >/dev/null
  t1=$(now_ms)
  emit "$EXP" "$variant" build_ms $((t1 - t0))
  emit "$EXP" "$variant" install_ms "$(docker run --rm x1-apt cat /x1_install_ms)"
  emit "$EXP" "$variant" mem_avail_mb "$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)"
  docker rmi -f x1-apt >/dev/null 2>&1 || true
}

for _ in $(seq 1 "$X_ROUNDS"); do
  for v in off "$X"; do build_round "$v"; done
done
dataroot_tmpfs_off
