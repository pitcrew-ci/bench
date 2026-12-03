# shellcheck shell=bash
# Helpers of the suite S hooks. Source this file.
# The containers of the cell: all BENCH_SVC_<NAME>_ID variables of the job.
bench_containers() {
  local name
  for name in $(compgen -e | grep -E '^BENCH_SVC_[A-Z_]+_ID$'); do
    printf '%s\n' "${!name}"
  done
}
# The service name of the cell for pit: the folder name without the "s-" prefix.
bench_service() {
  basename "$BENCH_CELL_DIR" | sed 's/^s-//'
}
