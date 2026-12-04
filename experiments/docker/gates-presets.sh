#!/usr/bin/env bash
# shellcheck disable=SC2034  # the callers read the P_* and HOPTS variables
# X2: the pit garage presets as pit prints them (pit main, commit 6bbc737).
# preset_load NAME FORM sets:
#   P_OPTS   docker run options (tmpfs, env) of the form
#   P_IMAGE  the image
#   P_ARGS   the server arguments
#   P_HEALTH the health command of the services format today
#   P_HEALTH_NEW the health command of the spec (3.3: postgres gets -h 127.0.0.1)
#   P_PERIOD, P_INTERVAL  the start-period and start-interval of the spec (3.2)
#   P_READY  a command in the container that does one real query
# FORM is services (pit garage preset NAME --format services) or
# dockerargs (--format docker-args), or plain (the image with only the
# variables that it needs to start).
# The elasticsearch image of pit has no tag, and the registry has no
# "latest" tag, so X2 uses a fixed tag (X2_ES_TAG).

X2_ES_TAG="${X2_ES_TAG:-9.5.7}"

preset_load() {
  local name="$1" form="$2"
  P_OPTS=() P_ARGS=() P_IMAGE="" P_HEALTH="" P_HEALTH_NEW="" P_READY=""
  P_PERIOD="" P_INTERVAL=""
  local tmpfs="" svc_env=() base_env=() need_env=()
  case "$name" in
    postgres)
      P_IMAGE=postgres
      P_ARGS=(-c fsync=off -c synchronous_commit=off -c full_page_writes=off -c wal_level=minimal
        -c max_wal_senders=0 -c max_wal_size=512MB -c checkpoint_timeout=30min)
      base_env=(-e POSTGRES_INITDB_ARGS=--no-sync)
      need_env=(-e POSTGRES_PASSWORD=postgres)
      tmpfs=/var/lib/postgresql
      P_HEALTH='pg_isready -U postgres'
      P_HEALTH_NEW='pg_isready -U postgres -h 127.0.0.1'
      P_PERIOD=60s P_INTERVAL=200ms
      P_READY="psql -U postgres -h 127.0.0.1 -tAc 'select 1'"
      ;;
    redis|valkey)
      if [ "$name" = redis ]; then P_IMAGE=redis; else P_IMAGE=valkey/valkey; fi
      P_ARGS=(--save '' --appendonly no)
      P_HEALTH="$name-cli ping"
      [ "$name" = redis ] || P_HEALTH="valkey-cli ping"
      P_HEALTH_NEW="$P_HEALTH"
      P_PERIOD=60s P_INTERVAL=200ms
      P_READY="${P_HEALTH%% *} -h 127.0.0.1 ping | grep -q PONG"
      ;;
    mysql|mariadb)
      P_IMAGE="$name"
      P_ARGS=(--skip-log-bin --innodb-flush-log-at-trx-commit=0 --innodb-doublewrite=0 --performance-schema=OFF)
      tmpfs=/var/lib/mysql
      if [ "$name" = mysql ]; then
        need_env=(-e MYSQL_ALLOW_EMPTY_PASSWORD=yes)
        P_HEALTH='mysqladmin ping -h 127.0.0.1 --silent'
        P_READY="mysql -h 127.0.0.1 -uroot -e 'select 1'"
      else
        need_env=(-e MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=1)
        P_HEALTH='healthcheck.sh --connect --innodb_initialized'
        P_READY="mariadb -h 127.0.0.1 -uroot -e 'select 1'"
      fi
      P_HEALTH_NEW="$P_HEALTH"
      P_PERIOD=120s P_INTERVAL=500ms
      ;;
    mongodb)
      P_IMAGE=mongo
      P_ARGS=(--wiredTigerCacheSizeGB 0.5)
      tmpfs=/data/db
      P_HEALTH="mongosh --quiet --eval 'db.hello().ok'"
      P_HEALTH_NEW="$P_HEALTH"
      P_PERIOD=60s P_INTERVAL=500ms
      P_READY="mongosh --quiet --eval 'db.getSiblingDB(\"x2\").t.insertOne({a:1}).acknowledged' | grep -q true"
      ;;
    elasticsearch|opensearch)
      if [ "$name" = elasticsearch ]; then
        P_IMAGE="docker.elastic.co/elasticsearch/elasticsearch:$X2_ES_TAG"
        base_env=(-e "ES_JAVA_OPTS=-Xms512m -Xmx512m -XX:TieredStopAtLevel=1"
          -e ingest.geoip.downloader.enabled=false)
        need_env=(-e discovery.type=single-node -e xpack.security.enabled=false)
      else
        P_IMAGE=opensearchproject/opensearch
        base_env=(-e "OPENSEARCH_JAVA_OPTS=-Xms512m -Xmx512m -XX:TieredStopAtLevel=1")
        need_env=(-e discovery.type=single-node -e DISABLE_SECURITY_PLUGIN=true -e DISABLE_INSTALL_DEMO_CONFIG=true)
      fi
      P_HEALTH='curl -fs http://localhost:9200/_cluster/health'
      P_HEALTH_NEW="$P_HEALTH"
      P_PERIOD=180s P_INTERVAL=1s
      P_READY="curl -fs http://localhost:9200/_cluster/health >/dev/null"
      ;;
    *) echo "unknown preset $name" >&2; return 1 ;;
  esac
  svc_env=("${base_env[@]}" "${need_env[@]}")
  case "$form" in
    services)
      [ -n "$tmpfs" ] && P_OPTS+=(--tmpfs "$tmpfs:rw,size=1g")
      P_OPTS+=("${svc_env[@]}")
      ;;
    dockerargs)
      # docker-args has no size on the tmpfs, and it has no variables that
      # only the services format adds. X2 adds them (need_env), else the
      # image does not start.
      [ -n "$tmpfs" ] && P_OPTS+=(--tmpfs "$tmpfs")
      P_OPTS+=("${svc_env[@]}")
      ;;
    plain)
      P_OPTS+=("${need_env[@]}")
      P_ARGS=()
      ;;
    *) echo "unknown form $form" >&2; return 1 ;;
  esac
}

# The health options of the services format today.
health_present() { HOPTS=(--health-cmd "$P_HEALTH" --health-interval 2s --health-timeout 5s --health-retries 30); }
# The health options of the spec (3.2, 3.3).
health_new() {
  HOPTS=(--health-cmd "$P_HEALTH_NEW" --health-interval 2s --health-timeout 5s --health-retries 30
    --health-start-period "$P_PERIOD" --health-start-interval "$P_INTERVAL")
}

# wait_ready NAME START_MS LIMIT_MS: run P_READY until it works. Prints ms.
wait_ready() {
  local name="$1" start="$2" limit="${3:-240000}"
  while :; do
    if docker exec "$name" sh -c "$P_READY" >/dev/null 2>&1; then echo $(($(now_ms) - start)); return 0; fi
    if [ $(($(now_ms) - start)) -gt "$limit" ]; then echo -1; return 1; fi
    if [ "$(docker inspect -f '{{.State.Running}}' "$name" 2>/dev/null)" != true ]; then echo -1; return 1; fi
    sleep 0.1
  done
}
