#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# X8: start of a database for a job. One job is one measurement of one variant.
# Steps of a job (each step calls this script with one mode):
#   first    the first step of the job: the time of its start
#   install  the fixed install step: a new venv and pip install of the pinned
#            suite S client packages (cells/S/requirements.txt, with hashes, no pip cache)
#   start    step variants only: docker run with the pit garage preset, then a wait for
#            "healthy" (step-seccomp adds the seccomp profile of pit undercut)
#   wait     bg-garage and bg-pit only: the wait for "healthy" of the container that an earlier step
#            started in the background (start_ms is the time of this wait)
#   work     the fixed database test: a SELECT 1 wait, then the suite S driver of the
#            database (schema or database create and drop, single-row commits)
# Each line: exp x8-<db> <variant> <metric>=<value>. The epoch_* values are epoch ms of
# the runner clock. aggregate.py subtracts the job start of the GitHub API from them.
# Env: X_DB, X_VARIANT, X_ROUND, X_PORT, X_CASES, X_REF (image@digest), X_TAG,
#      X_SVC_ID (the services container, empty for the step variants), X_OUT.
set -euo pipefail
D="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$D/../.." && pwd)"
X_OUT="${X_OUT:-${RUNNER_TEMP:-/tmp}/x8-results.txt}"
W="${RUNNER_TEMP:-/tmp}/x8"
mkdir -p "$W"
now_ms() { date +%s%3N; }
E="x8-$X_DB"
emit() { local l="exp $E $X_VARIANT $1=$2"; echo "$l"; echo "$l" >>"$X_OUT"; }
note() { local l="note $*"; echo "$l"; echo "$l" >>"$X_OUT"; }
CNAME=x8db
# pit garage start names its container.
if [ "${X_VARIANT:-}" = bg-pit ]; then CNAME=pit-postgres; fi

container() {
  if [ -n "${X_SVC_ID:-}" ]; then echo "$X_SVC_ID"; else echo "$CNAME"; fi
}

# The first "healthy" event of the container, in epoch ms (from the Docker event log).
healthy_event_ms() {
  local c since ns
  c=$(container)
  since=$(($(cat "$W/epoch_first") / 1000 - 900))
  docker events --since "$since" --until "$(($(date +%s) + 1))" --filter "container=$c" \
    --format '{{.TimeNano}} {{.Action}}' >"$W/events.txt"
  ns=$(awk '$2 == "health_status:" && $3 == "healthy" {print $1; exit}' "$W/events.txt")
  [ -n "$ns" ] && echo "${ns:0:13}"
}

case "$1" in
  first)
    # The first step of the job wrote epoch_first0 before the action and the checkout.
    t=$(cat "$W/epoch_first0" 2>/dev/null || now_ms)
    echo "$t" >"$W/epoch_first"
    note "id label=${X_RUNNER_LABEL:-local} db=$X_DB variant=$X_VARIANT round=$X_ROUND run=${GITHUB_RUN_ID:-0} attempt=${GITHUB_RUN_ATTEMPT:-1}"
    emit epoch_first "$t"
    note "facts nproc=$(nproc) mem_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo) image=${ImageOS:-unknown}-${ImageVersion:-unknown} docker=$(docker version -f '{{.Server.Version}}' 2>/dev/null || echo none)"
    ;;
  install)
    t0=$(now_ms)
    rm -rf "$W/venv"
    python3 -m venv "$W/venv"
    "$W/venv/bin/pip" install -q --no-cache-dir --disable-pip-version-check --require-hashes -r "$REPO/cells/S/requirements.txt"
    t1=$(now_ms)
    emit install_ms $((t1 - t0))
    emit epoch_install_end "$t1"
    ;;
  start)
    name=${X_REF%@*}
    sec=()
    if [ "$X_VARIANT" = step-seccomp ]; then
      if [ -z "${PIT_SECCOMP_PROFILE:-}" ] || [ ! -f "$PIT_SECCOMP_PROFILE" ]; then
        note "fail $E $X_VARIANT no seccomp profile"
        exit 1
      fi
      sec=(--security-opt "seccomp=$PIT_SECCOMP_PROFILE")
    fi
    # The preset with its health options. pit takes a tag only, so the pinned
    # reference replaces the image word name:tag.
    args=" $(pit garage preset "$X_DB" --version "$X_TAG" --format docker-args --health) "
    case "$args" in *" $name:$X_TAG "*) ;; *) note "fail $E $X_VARIANT no image word $name:$X_TAG"; exit 1 ;; esac
    args=${args/ $name:$X_TAG / $X_REF }
    echo "docker run args:$args"
    t0=$(now_ms)
    emit epoch_run "$t0"
    eval "docker run -d --name $CNAME -p $X_PORT:$X_PORT ${sec[*]@Q} $args" >/dev/null
    # A user script waits for "healthy" with a short poll.
    s=starting
    while [ "$s" != healthy ]; do
      s=$(docker inspect -f '{{.State.Health.Status}}' "$CNAME")
      if [ "$s" = unhealthy ] || [ $(($(now_ms) - t0)) -gt 300000 ]; then
        docker logs "$CNAME" 2>&1 | tail -n 30
        note "fail $E $X_VARIANT state=$s"
        exit 1
      fi
      [ "$s" = healthy ] || sleep 0.1
    done
    t1=$(now_ms)
    emit start_ms $((t1 - t0))
    if [ "$X_VARIANT" = step-seccomp ]; then
      note "seccomp $(docker inspect -f '{{json .HostConfig.SecurityOpt}}' "$CNAME")"
    fi
    ;;
  wait)
    t0=$(now_ms)
    if [ "$X_VARIANT" = bg-pit ]; then
      if ! pit garage start --wait; then
        note "fail $E $X_VARIANT pit garage start --wait"
        exit 1
      fi
      t1=$(now_ms)
      emit epoch_run "$(cat "$W/epoch_bg")"
      emit start_ms $((t1 - t0))
      exit 0
    fi
    s=starting
    while [ "$s" != healthy ]; do
      # The image pull can still run. The container does not exist then.
      s=$(docker inspect -f '{{.State.Health.Status}}' "$CNAME" 2>/dev/null || echo none)
      rc=$(cat "$W/bg.rc" 2>/dev/null || echo 0)
      if [ "$rc" != 0 ] || [ "$s" = unhealthy ] || [ $(($(now_ms) - t0)) -gt 300000 ]; then
        cat "$W/bg.log" 2>/dev/null || true
        docker logs "$CNAME" 2>&1 | tail -n 30 || true
        note "fail $E $X_VARIANT state=$s docker_run_rc=$rc"
        exit 1
      fi
      [ "$s" = healthy ] || sleep 0.1
    done
    t1=$(now_ms)
    emit epoch_run "$(cat "$W/epoch_bg")"
    emit start_ms $((t1 - t0))
    ;;
  work)
    c=$(container)
    t0=$(now_ms)
    "$W/venv/bin/python" "$D/ready.py" "$X_DB" "$X_PORT" 180
    t1=$(now_ms)
    emit ready_ms $((t1 - t0))
    rc=0
    BENCH_DRIVER_PORT=$X_PORT BENCH_S_CASES=$X_CASES BENCH_RESULT_FILE="$W/result.txt" \
      "$W/venv/bin/python" "$REPO/cells/S/s-$X_DB/driver.py" 2>"$W/driver.log" || rc=$?
    t2=$(now_ms)
    if [ "$rc" -ne 0 ]; then
      tail -n 5 "$W/driver.log"
      note "fail $E $X_VARIANT driver rc=$rc $(tr '\n' ' ' <"$W/result.txt" 2>/dev/null)"
      exit 1
    fi
    emit work_ms $((t2 - t1))
    emit epoch_end "$t2"
    # After the clock: docker events --until takes whole seconds. The query asks until the
    # next second, so that an event of the current second is in the output, and waits for it.
    h=$(healthy_event_ms || true)
    if [ -n "$h" ]; then emit epoch_healthy "$h"; else note "fail $E $X_VARIANT no healthy event"; fi
    st=$(docker inspect -f '{{.State.StartedAt}}' "$c")
    emit epoch_cstart "$(date -d "$st" +%s%3N)"
    note "container $(docker inspect -f '{{.Config.Image}} {{json .Config.Cmd}} {{json .HostConfig.Tmpfs}}' "$c")"
    ;;
  *)
    echo "usage: x8.sh first|install|start|wait|work" >&2
    exit 2
    ;;
esac
