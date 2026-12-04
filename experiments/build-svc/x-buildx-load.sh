#!/usr/bin/env bash
# x-buildx-load: the cost of "--load" with the docker-container builder.
#   off:        docker-container builder (docker/setup-buildx-action default), build --load
#   docker:     the default builder (docker driver), build into the image store
#   containerd: the containerd image store, the default builder
# Workload: the Python service image (Superset requirements, about 1 GB).
# Scenarios: cold (no image, no build cache, no base image, as on a fresh runner)
#            warm (the second build on the same runner: one app file changed).
# Metric: ms from the build command to a successful "docker run" of the image.
set -euo pipefail
# shellcheck source=experiments/build-svc/lib.sh
source "$(dirname "$0")/lib.sh"
E=x-buildx-load
ctx="$B_WORK/py"
prep_py "$ctx"
docker_setup

store() {
  # store overlay2|containerd: switch the image store (restarts Docker).
  if [ "$1" = containerd ]; then
    docker_config '{"features": {"containerd-snapshotter": true}}'
  else
    docker_config '{}'
  fi
}

build_run() {
  # build_run <variant> <scenario> <round>
  local v="$1" sc="$2" r="$3" log="$B_LOGS/$E-$1-$2-$3.log" t0 total args=()
  if [ "$v" = off ]; then
    docker buildx inspect --bootstrap x3c >/dev/null
    args=(--builder x3c --load)
  else
    args=(--builder default)
  fi
  setup=0
  if [ "$sc" = cold ]; then
    # A fresh runner: no image, no build cache, no base image.
    docker image ls -q x3c-load | sort -u | xargs -r docker rmi -f >/dev/null 2>&1 || true
    docker image ls -q python | sort -u | xargs -r docker rmi -f >/dev/null 2>&1 || true
    docker builder prune -af >/dev/null
    if [ "$v" = off ]; then
      # The setup step of a fresh runner: pull BuildKit and start the builder container.
      docker buildx rm -f x3c >/dev/null 2>&1 || true
      docker image ls -q moby/buildkit | xargs -r docker rmi -f >/dev/null 2>&1 || true
      t0=$(now_ms)
      builder_create x3c
      setup=$(($(now_ms) - t0))
      emit "$E-$sc" "$v" setup_ms "$setup"
    fi
  fi
  echo "$v-$sc-$r" >"$ctx/app/stamp"
  t0=$(now_ms)
  timed "$log" docker buildx build --progress=plain "${args[@]}" "${PY_ARGS[@]}" -t "x3c-load:$v" "$ctx"
  docker run --rm "x3c-load:$v" | grep -q "x3c app ok $v-$sc-$r"
  total=$(($(now_ms) - t0))
  emit "$E-$sc" "$v" total_ms "$total"
  emit "$E-$sc" "$v" total_setup_ms $((total + setup))
  emit "$E-$sc" "$v" build_ms "$T_MS"
  emit "$E-$sc" "$v" export_ms "$(plain_ms "$log" '^exporting to')"
  if [ "$r" = 1 ]; then
    note "$E-$sc $v log_markers=$(grep -oE 'exporting to (docker image format|image)|sending tarball|importing to docker|naming to' "$log" | sort -u | tr ' \n' '_,')"
    note "$E-$sc $v image_size_mb=$(( $(docker image inspect -f '{{.Size}}' "x3c-load:$v") / 1048576 ))"
  fi
}

rewarm() {
  # A Docker restart can drop the build cache of the default builder. Fill the caches again
  # (not measured), so that "warm" always means a warm cache.
  if [ "${1:-}" = containerd ]; then
    docker buildx build -q --builder default "${PY_ARGS[@]}" -t x3c-load:containerd "$ctx" >/dev/null
    return
  fi
  docker buildx inspect --bootstrap x3c >/dev/null
  docker buildx build -q --builder x3c --load "${PY_ARGS[@]}" -t x3c-load:off "$ctx" >/dev/null
  docker buildx build -q --builder default "${PY_ARGS[@]}" -t x3c-load:docker "$ctx" >/dev/null
}

store overlay2
builder_create x3c
note "$E driver_off=$(docker buildx inspect x3c | awk '/^Driver:/ {print $2}') driver_default=$(docker buildx inspect default | awk '/^Driver:/ {print $2}')"
note "$E buildkit_off=$(docker buildx inspect x3c | awk '/BuildKit version:/ {print $3}')"
store containerd
note "$E containerd_store=$(docker info -f '{{range .DriverStatus}}{{index . 0}}={{index . 1}};{{end}}' | tr ' ' '_')"
store overlay2
rewarm

for r in $(seq 1 "$X_ROUNDS"); do
  for sc in warm cold; do
    if [ $((r % 2)) -eq 1 ]; then order=(off docker); else order=(docker off); fi
    for v in "${order[@]}"; do build_run "$v" "$sc" "$r"; done
  done
  store containerd
  rewarm containerd
  for sc in warm cold; do build_run containerd "$sc" "$r"; done
  store overlay2
  rewarm
done
