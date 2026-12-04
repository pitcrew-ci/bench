#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# K7: the first step of a job with one services: entry (mysql or mariadb).
# The runner started the service and waited for "healthy" in the step
# "Initialize containers". k7-collect.py reads the times of that step from
# the job log. This step records what the log does not hold:
#   first_query_ok  1 when one real query works at once
#   db_created      1 when the database that the job env asks for exists
#   step_gap_ms, healthy_ms  as in the X2 probe
# The job env has MYSQL_DATABASE (MARIADB_DATABASE) = appdb. An image from
# preinit was built without it, so the documented result is db_created=0.
# Env: CID (the service container id), DB, VARIANT.
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
t_step=$(date +%s%N)
cli=mysql
[ "$DB" = mariadb ] && cli=mariadb
q() { docker exec "$CID" "$cli" -h 127.0.0.1 -uroot -N -e "$1"; }
ok=0
if q 'select 1' >/dev/null 2>&1; then ok=1; fi
created=0
if [ "$(q "SHOW DATABASES LIKE 'appdb'" 2>/dev/null | wc -l)" = 1 ]; then created=1; fi
read -r gap healthy < <(docker inspect "$CID" | python3 -c '
import json, sys
from datetime import datetime
def ns(s):
    head, _, frac = s.rstrip("Z").partition(".")
    frac = (frac + "000000")[:6]
    return int(datetime.fromisoformat(head + "." + frac + "+00:00").timestamp() * 1e9)
c = json.load(sys.stdin)[0]
start = ns(c["State"]["StartedAt"])
log = (c["State"].get("Health") or {}).get("Log") or []
first_ok = next((i for i, e in enumerate(log) if e["ExitCode"] == 0), None)
healthy = -1
if first_ok is not None and (first_ok > 0 or len(log) < 5):
    healthy = (ns(log[first_ok]["End"]) - start) // 1000000
print((int(sys.argv[1]) - start) // 1000000, healthy)
' "$t_step")
note "k7 db=$DB variant=$VARIANT docker=$(docker version --format '{{.Server.Version}}') kernel=$(uname -r) arch=$(uname -m)"
note "k7 image=$(docker inspect -f '{{.Config.Image}}' "$CID") size_mb=$(docker image inspect -f '{{.Size}}' "$(docker inspect -f '{{.Image}}' "$CID")" | awk '{print int($1/1048576)}')"
emit "k7-$DB" "$VARIANT" first_query_ok "$ok"
emit "k7-$DB" "$VARIANT" db_created "$created"
emit "k7-$DB" "$VARIANT" step_gap_ms "$gap"
emit "k7-$DB" "$VARIANT" healthy_ms "$healthy"
