#!/usr/bin/env bash
# K5 x-seccomp-presets: the gain of the seccomp no-sync profile on top of
# each pit preset.
#   plain:   the image with only the variables that it needs to start
#   preset:  pit garage preset NAME --format docker-args
#   seccomp: the preset and --security-opt seccomp=<nosync profile>
# Metrics: ready_ms (docker run to the first real query) and one write
# workload for each preset, with the disk writes during the workload.
# With K5_COMPOSE=1 the job also runs Compose with
# security_opt: ["seccomp=${PIT_SECCOMP_PROFILE}"] and the variable not set.
# Usage: k5-seccomp-presets.sh PRESET...
set -euo pipefail
# shellcheck source=experiments/docker/lib.sh
source "$(dirname "$0")/lib.sh"
# shellcheck source=experiments/docker/gates-presets.sh
source "$(dirname "$0")/gates-presets.sh"
PROFILE="$RUNNER_TEMP/nosync.json"
C=x2s

for p in "$@"; do
  preset_load "$p" dockerargs
  docker pull -q "$P_IMAGE" >/dev/null
  note "k5 image $p=$(docker image inspect -f '{{index .RepoDigests 0}}' "$P_IMAGE")"
done

sqlf="$RUNNER_TEMP/k5-inserts.sql"
{
  echo 'create database x2; use x2; create table t(id int auto_increment primary key, v varchar(40)) engine=innodb;'
  for i in $(seq 1 2000); do echo "insert into t(v) values('row $i');"; done
} >"$sqlf"

# timed NAME METRIC COMMAND...: run the command, emit ms and disk writes.
timed() {
  local exp="$1" variant="$2" metric="$3" d0 d1 t0 t1
  shift 3
  read -r -a d0 <<<"$(disk_counts)"
  t0=$(now_ms)
  if ! "$@" >/dev/null 2>"$RUNNER_TEMP/k5-err.txt"; then
    note "k5 failed $exp $variant $metric: $(tail -c 300 "$RUNNER_TEMP/k5-err.txt" | tr '\n' ' ')"
    emit "$exp" "$variant" "$metric" -1
    return 0
  fi
  t1=$(now_ms)
  read -r -a d1 <<<"$(disk_counts)"
  emit "$exp" "$variant" "$metric" $((t1 - t0))
  emit "$exp" "$variant" "${metric%_ms}_disk_writes" $((d1[0] - d0[0]))
}

workload() {
  local p="$1" v="$2" e="k5-$1" out tps
  case "$p" in
    postgres)
      timed "$e" "$v" init_ms docker exec $C pgbench -U postgres -h 127.0.0.1 -i -s 10 -q postgres
      out=$(docker exec $C pgbench -U postgres -h 127.0.0.1 -c 4 -j 2 -T 10 postgres 2>&1) || true
      tps=$(echo "$out" | awk '/^tps = / {print int($3); exit}')
      emit "$e" "$v" tps "${tps:-0}"
      ;;
    mysql|mariadb)
      local cli=mysql
      [ "$p" = mariadb ] && cli=mariadb
      timed "$e" "$v" insert_ms sh -c "docker exec -i $C $cli -h 127.0.0.1 -uroot <'$sqlf'"
      note "k5 $p $v rows=$(docker exec $C $cli -h 127.0.0.1 -uroot -N -e 'select count(*) from x2.t' 2>&1 || true)"
      ;;
    mongodb)
      timed "$e" "$v" insert_ms docker exec $C mongosh --quiet --eval \
        'for (let i = 0; i < 2000; i++) { db.getSiblingDB("x2").t.insertOne({i: i}) }'
      timed "$e" "$v" insert_j_ms docker exec $C mongosh --quiet --eval \
        'for (let i = 0; i < 300; i++) { db.getSiblingDB("x2").j.insertOne({i: i}, {writeConcern: {w: 1, j: true}}) }'
      ;;
    redis|valkey)
      timed "$e" "$v" set_ms docker exec $C "${p}-benchmark" -h 127.0.0.1 -q -n 20000 -t set,lpush
      ;;
    elasticsearch|opensearch)
      docker exec $C curl -fs -XPUT localhost:9200/x2 -H 'Content-Type: application/json' \
        -d '{"settings":{"number_of_shards":1,"number_of_replicas":0}}' >/dev/null || note "k5 create index failed $p $v"
      # shellcheck disable=SC2016  # the container shell expands $i
      timed "$e" "$v" index_ms docker exec $C sh -c \
        'i=0; while [ $i -lt 300 ]; do curl -fs -XPOST localhost:9200/x2/_doc -H "Content-Type: application/json" -d "{\"i\":$i}" >/dev/null || exit 1; i=$((i+1)); done'
      ;;
  esac
}

k5_round() {
  local p="$1" v="$2" sec=() t0 r form=dockerargs
  [ "$v" = plain ] && form=plain
  [ "$v" = seccomp ] && sec=(--security-opt "seccomp=$PROFILE")
  preset_load "$p" "$form"
  docker rm -f $C >/dev/null 2>&1 || true
  t0=$(now_ms)
  docker run -d --name $C "${sec[@]}" "${P_OPTS[@]}" "$P_IMAGE" "${P_ARGS[@]}" >/dev/null
  r=$(wait_ready $C "$t0" 300000) || { docker logs --tail 30 $C >&2 || true; }
  emit "k5-$p" "$v" ready_ms "$r"
  [ "$r" != -1 ] && workload "$p" "$v"
  docker rm -f $C >/dev/null
}

for _ in $(seq 1 "$X_ROUNDS"); do
  for p in "$@"; do
    for v in plain preset seccomp; do k5_round "$p" "$v"; done
  done
done

if [ "${K5_COMPOSE:-0}" = 1 ]; then
  d="$RUNNER_TEMP/k5-compose"
  mkdir -p "$d"
  cp "$RUNNER_TEMP/gofsync" "$d/gofsync"
  cat >"$d/compose.yaml" <<'YAML'
services:
  probe:
    image: alpine:3.22
    command: ["/gofsync", "probe"]
    volumes: ["./gofsync:/gofsync:ro"]
    security_opt: ["seccomp=${PIT_SECCOMP_PROFILE}"]
YAML
  note "k5 compose_version=$(docker compose version --short)"
  for v in unset set; do
    if [ "$v" = set ]; then export PIT_SECCOMP_PROFILE="$PROFILE"; else unset PIT_SECCOMP_PROFILE; fi
    set +e
    out=$(cd "$d" && docker compose -p x2c up --no-color --abort-on-container-exit 2>&1)
    rc=$?
    set -e
    (cd "$d" && docker compose -p x2c down >/dev/null 2>&1) || true
    note "k5 compose_$v rc=$rc"
    # The first lines and the error lines hold the reason; a Go panic adds a long stack.
    { echo "$out" | head -n 4; echo "$out" | grep -iE 'panic|error|warn|seccomp' | head -n 6 || true; } \
      | sed "s/^/note k5 compose_$v out: /" | tee -a "$X_OUT"
  done
  unset PIT_SECCOMP_PROFILE
fi
