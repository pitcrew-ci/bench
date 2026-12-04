#!/usr/bin/env bash
# x-db-coldstart: time to ready of MySQL 8.4 and MariaDB 11 containers, and a first schema load.
# All variants use the pit garage preset (tmpfs data directory, --skip-log-bin,
# --innodb-flush-log-at-trx-commit=0, --innodb-doublewrite=0, --performance-schema=OFF)
# and the fast health check (start interval 200 ms). No seccomp profile.
# Variants:
#   off:     the official image
#   skip-tz: plus MYSQL_INITDB_SKIP_TZINFO=1 (MariaDB: MARIADB_INITDB_SKIP_TZINFO=1)
#   preinit: an image with an initialized data directory, copied into the tmpfs at start
# Metric: ms from "docker run" to the first "SELECT 1" over TCP (ready), to "healthy",
# and the ms of a first schema load (the bench driver of s-mysql with 60 cases).
set -euo pipefail
# shellcheck source=experiments/build-svc/lib.sh
source "$(dirname "$0")/lib.sh"
E=x-db-coldstart
REPO=$(cd "$B_DIR/../.." && pwd)
venv="$B_WORK/venv"
python3 -m venv "$venv"
"$venv/bin/pip" install -q --require-hashes -r "$REPO/cells/S/requirements.txt"
PRESET=(--skip-log-bin --innodb-flush-log-at-trx-commit=0 --innodb-doublewrite=0 --performance-schema=OFF)
PORT=13306

setup_db() {
  DB="$1"
  case "$DB" in
    mysql)
      IMG=$(lock_image mysql); SERVER=mysqld
      ENVS=(-e MYSQL_ALLOW_EMPTY_PASSWORD=yes); TZ_ENV=MYSQL_INITDB_SKIP_TZINFO
      HC="mysqladmin ping -h 127.0.0.1 --silent" ;;
    mariadb)
      IMG=$(lock_image mariadb); SERVER=mariadbd
      ENVS=(-e MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=1); TZ_ENV=MARIADB_INITDB_SKIP_TZINFO
      HC="healthcheck.sh --connect --innodb_initialized" ;;
  esac
  docker pull -q "$IMG" >/dev/null
  # The pre-initialized image: run the official init once, stop the server cleanly, keep the files.
  local seed="$B_WORK/seed-$DB" bctx="$B_WORK/preinit-$DB"
  sudo rm -rf "$seed" "$bctx"
  mkdir -p "$seed" "$bctx"
  docker run -d --name x3c-seed -p "$PORT:3306" "${ENVS[@]}" -v "$seed:/var/lib/mysql" "$IMG" "${PRESET[@]}" >/dev/null
  "$venv/bin/python" "$B_DIR/db/ready.py" "$PORT" 180
  docker stop -t 60 x3c-seed >/dev/null
  docker rm x3c-seed >/dev/null
  sudo cp -a "$seed" "$bctx/seed"
  sudo chmod -R a+rX "$bctx/seed"
  cp "$B_DIR/db/preinit.sh" "$bctx/"
  printf 'FROM %s\nCOPY --chown=mysql:mysql seed/ /x3c-seed/\nCOPY preinit.sh /usr/local/bin/x3c-preinit.sh\nENTRYPOINT ["x3c-preinit.sh"]\nCMD ["%s"]\n' \
    "$IMG" "$SERVER" >"$bctx/Dockerfile"
  docker build -q -t "x3c-preinit-$DB" "$bctx" >/dev/null
  note "$E-$DB seed_mb=$(sudo du -sm "$seed" | cut -f1) image=$IMG"
}

measure() {
  local v="$1" r="$2" t0 ready healthy work img="$IMG" extra=()
  case "$v" in
    skip-tz) extra=(-e "$TZ_ENV=1") ;;
    preinit) img="x3c-preinit-$DB" ;;
  esac
  docker rm -f x3c-db >/dev/null 2>&1 || true
  t0=$(now_ms)
  docker run -d --name x3c-db -p "$PORT:3306" "${ENVS[@]}" "${extra[@]}" \
    --tmpfs /var/lib/mysql:rw,size=1g \
    --health-cmd "$HC" --health-interval 2s --health-timeout 5s --health-retries 30 \
    --health-start-period 60s --health-start-interval 200ms \
    "$img" "${PRESET[@]}" >/dev/null
  if ! "$venv/bin/python" "$B_DIR/db/ready.py" "$PORT" 180; then
    docker logs x3c-db 2>&1 | tail -n 30 >&2
    emit "$E-$DB" "$v" failed 1
    return 0
  fi
  ready=$(($(now_ms) - t0))
  healthy=$(wait_healthy x3c-db "$t0" 180000) || true
  t1=$(now_ms)
  BENCH_DRIVER_PORT=$PORT BENCH_S_CASES=60 BENCH_RESULT_FILE="$B_WORK/result.txt" \
    "$venv/bin/python" "$REPO/cells/S/s-$DB/driver.py" >/dev/null 2>"$B_LOGS/$E-driver.log" ||
    note "$E-$DB $v driver_failed $(tr '\n' ' ' <"$B_WORK/result.txt")"
  work=$(($(now_ms) - t1))
  emit "$E-$DB" "$v" ready_ms "$ready"
  emit "$E-$DB" "$v" healthy_ms "$healthy"
  emit "$E-$DB" "$v" work_ms "$work"
  emit "$E-$DB" "$v" total_ms $((ready + work))
  if [ "$r" = 1 ]; then
    local tz temp
    tz=$("$venv/bin/python" -c "import pymysql; c=pymysql.connect(host='127.0.0.1', port=$PORT, user='root', password=''); k=c.cursor(); k.execute('SELECT COUNT(*) FROM mysql.time_zone_name'); print(k.fetchone()[0])")
    temp=$(docker logs x3c-db 2>&1 | grep -ciE 'temporary server|initializing database' || true)
    note "$E-$DB $v tz_names=$tz init_log_lines=$temp"
  fi
  docker rm -f x3c-db >/dev/null
}

for db in mysql mariadb; do
  setup_db "$db"
  for r in $(seq 1 "$X_ROUNDS"); do
    vs=(off skip-tz preinit)
    for i in 0 1 2; do measure "${vs[$(((i + r) % 3))]}" "$r"; done
  done
done
