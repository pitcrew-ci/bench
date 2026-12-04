#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# Prototype of `pit garage preinit NAME --tag REF [--env K=V]` (decision 7a).
# Usage: k7-preinit.sh <mysql|mariadb> <ref> [--env K=V ...]
# 1. Starts the official image (the pinned digest) with the preset arguments,
#    the preset env and each --env.
# 2. Waits for the health command of the preset.
# 3. Stops the server with a clean shutdown and keeps the data directory.
# 4. Builds the image REF from the official image, the data directory and a
#    small entry script. The image has the label pit.garage.preinit=NAME.
# The data directory is a host folder here, not a tmpfs: Docker removes a
# tmpfs when the container stops, so a copy after the clean shutdown needs a
# folder. The caller pushes REF.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
name="$1" ref="$2"
shift 2
ENVS=()
while [ $# -gt 0 ]; do
  [ "$1" = --env ] || { echo "unknown argument $1" >&2; exit 2; }
  ENVS+=(-e "$2")
  shift 2
done
PRESET=(--skip-log-bin --innodb-flush-log-at-trx-commit=0 --innodb-doublewrite=0 --performance-schema=OFF)
IMG=$(lock_image "$name")
case "$name" in
  mysql) SERVER=mysqld; PRESET_ENV=(-e MYSQL_ALLOW_EMPTY_PASSWORD=yes); HC="mysqladmin ping -h 127.0.0.1 --silent" ;;
  mariadb) SERVER=mariadbd; PRESET_ENV=(-e MARIADB_ALLOW_EMPTY_ROOT_PASSWORD=1); HC="healthcheck.sh --connect --innodb_initialized" ;;
  *) echo "preinit supports mysql and mariadb only" >&2; exit 2 ;;
esac
seed="$KC_WORK/seed-$name"
ctx="$KC_WORK/preinit-$name"
sudo rm -rf "$seed" "$ctx"
mkdir -p "$seed" "$ctx"
docker pull -q "$IMG" >/dev/null
docker rm -f kc-seed >/dev/null 2>&1 || true
t0=$(now_ms)
docker run -d --name kc-seed "${PRESET_ENV[@]}" "${ENVS[@]}" -v "$seed:/var/lib/mysql" \
  --health-cmd "$HC" --health-interval 2s --health-timeout 5s --health-retries 60 \
  --health-start-period 120s --health-start-interval 200ms \
  "$IMG" "${PRESET[@]}" >/dev/null
h=$(wait_healthy kc-seed "$t0" 240000) || { docker logs kc-seed 2>&1 | tail -n 30 >&2; exit 1; }
version=$(docker exec kc-seed sh -c "$SERVER --version" | head -1 | tr -d '\r')
docker stop -t 60 kc-seed >/dev/null
rc=$(docker inspect -f '{{.State.ExitCode}}' kc-seed)
docker rm kc-seed >/dev/null
[ "$rc" = 0 ] || { echo "the server did not stop clean (exit $rc)" >&2; exit 1; }
sudo cp -a "$seed" "$ctx/seed"
sudo chmod -R a+rX "$ctx/seed"
cat >"$ctx/entry.sh" <<'SH'
#!/bin/sh
# Copy the pre-initialized data directory into an empty data directory (a tmpfs),
# then start the official entry script. It skips the init step when "mysql" exists.
set -e
if [ ! -d /var/lib/mysql/mysql ]; then
  cp -a /pit-preinit/. /var/lib/mysql/
fi
exec docker-entrypoint.sh "$@"
SH
chmod +x "$ctx/entry.sh"
printf 'FROM %s\nCOPY --chown=mysql:mysql seed/ /pit-preinit/\nCOPY entry.sh /usr/local/bin/pit-preinit.sh\nENTRYPOINT ["pit-preinit.sh"]\nCMD ["%s"]\nLABEL pit.garage.preinit=%s\nLABEL pit.garage.preinit.server="%s"\nLABEL org.opencontainers.image.source=https://github.com/pitcrew-ci/bench\n' \
  "$IMG" "$SERVER" "$name" "$version" >"$ctx/Dockerfile"
docker build -q -t "$ref" "$ctx" >/dev/null
note "k7 preinit name=$name healthy_ms=$h seed_mb=$(sudo du -sm "$seed" | cut -f1) image_mb=$(docker image inspect -f '{{.Size}}' "$ref" | awk '{print int($1/1048576)}') official_mb=$(docker image inspect -f '{{.Size}}' "$IMG" | awk '{print int($1/1048576)}')"
sudo rm -rf "$seed" "$ctx"
