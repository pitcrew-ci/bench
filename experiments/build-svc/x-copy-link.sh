#!/usr/bin/env bash
# x-copy-link: COPY --link in the runtime stage of a multi-stage image.
# Variants: off  Dockerfile.py as is (COPY --from=build /opt/venv ...)
#           link the same file with "COPY --link" on each COPY line
# Scenarios:
#   rebase: the builder cache is warm; the runtime base layer changes in each round
#           (a new BASE_PATCH value, as a weekly base image patch would do)
#   cold:   empty builder state and an empty registry
# Workload: the Python service image (Superset requirements, a venv of about 1 GB).
# Metric: ms of the build with the push to a local registry.
# Verification: in "rebase", the digest of the largest layer (the venv) stays the same for "link".
# The builds use --provenance=false, so the registry holds one plain manifest per tag.
set -euo pipefail
# shellcheck source=experiments/build-svc/lib.sh
source "$(dirname "$0")/lib.sh"
E=x-copy-link
ctx="$B_WORK/py"
prep_py "$ctx"
# Only the runtime stage gets --link, so both files share the cache of the build stage.
awk '/^FROM .* AS runtime/ {rt = 1} rt && /^COPY / {sub(/^COPY /, "COPY --link ")} {print}' \
  "$ctx/Dockerfile" >"$ctx/Dockerfile.link"
note "$E link_lines=$(grep -c '^COPY --link' "$ctx/Dockerfile.link")"
registry_start
builder_create x3c
declare -A last_layer=()

build() {
  # build <variant> <scenario> <round> [measure]
  local v="$1" sc="$2" r="$3" log="$B_LOGS/$E-$1-$2-$3.log" f="$ctx/Dockerfile" big
  [ "$v" = link ] && f="$ctx/Dockerfile.link"
  if [ "$sc" = cold ]; then
    builder_reset x3c
    registry_start
  fi
  timed "$log" docker buildx build --progress=plain --builder x3c "${PY_ARGS[@]}" -f "$f" \
    --build-arg "BASE_PATCH=$v-$sc-$r" --target runtime --provenance=false --push -t "localhost:5000/cl:$v" "$ctx"
  if [ "${4:-}" = measure ]; then
    emit "$E-$sc" "$v" build_ms "$T_MS"
    emit "$E-$sc" "$v" push_ms "$(plain_ms "$log" '^exporting to image|^pushing')"
  fi
  # Only the rebase builds compare the venv layer with the previous rebase build of the variant.
  [ "$sc" = rebase ] || return 0
  big=$(docker buildx imagetools inspect --raw "localhost:5000/cl:$v" | jq -r '.layers | max_by(.size) | .digest')
  if [ "${4:-}" = measure ] && [ -n "${last_layer[$v]:-}" ]; then
    if [ "$big" = "${last_layer[$v]}" ]; then emit "$E-$sc" "$v" venv_layer_same 1; else emit "$E-$sc" "$v" venv_layer_same 0; fi
  fi
  last_layer[$v]="$big"
}

# Fill the builder cache for both files (not measured).
build off rebase 0
build link rebase 0
for r in $(seq 1 "$X_ROUNDS"); do
  if [ $((r % 2)) -eq 1 ]; then order=(off link); else order=(link off); fi
  for v in "${order[@]}"; do build "$v" rebase "$r" measure; done
  for v in "${order[@]}"; do build "$v" cold "$r" measure; done
  # The next rebase round needs a warm cache for both files again.
  for v in "${order[@]}"; do build "$v" rebase "$r-w"; done
done
