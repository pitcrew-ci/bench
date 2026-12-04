#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
# x-pytest-xdist-pgtpl: parallel pytest with one PostgreSQL database for each worker.
# PostgreSQL 17 runs in Docker with fsync=off (as the pit garage preset).
# Workloads (X_WL):
#   sqlalchemy (the bench pin of r-sqlalchemy): off (one process), xdist (-n 4; the SQLAlchemy
#     plugin makes one database for each worker from a template itself).
#   wagtail (the bench pin of r-wagtail, run with pytest-django): off (one process),
#     xdist (-n 4; pytest-django migrates one test database for each worker),
#     pgtpl (-n 4; pit garage pg-template migrates one template and clones it 4 times;
#     the time includes the template and the clones).
set -euo pipefail
# shellcheck source=lib.sh
source "$(dirname "$0")/lib.sh"
E=x-pytest-xdist-pgtpl
X_WL="${X_WL:-sqlalchemy wagtail}"
SA_TESTS="${X_SA_TESTS:-test/sql test/base test/engine}"
# test_hook in test_audit_log.py is a plain function that asks for a fixture that does not exist;
# it errors in each variant, so it is deselected.
WT_TESTS="${X_WT_TESTS:-wagtail/tests --deselect wagtail/tests/test_audit_log.py::test_hook}"
PY="${X_PY:-python3}"
pn_facts

docker run -d --name x3pg -p 5432:5432 -e POSTGRES_PASSWORD=postgres postgres:17 \
  -c fsync=off -c synchronous_commit=off -c full_page_writes=off -c max_connections=200 >/dev/null
export PGHOST=127.0.0.1 PGPORT=5432 PGUSER=postgres PGPASSWORD=postgres
for _ in $(seq 1 120); do docker exec x3pg pg_isready -q -h 127.0.0.1 && break; sleep 0.5; done
note "facts postgres=$(docker exec x3pg postgres --version | awk '{print $3}') fsync=$(docker exec x3pg psql -U postgres -Atc 'show fsync')"
psql_q() { docker exec x3pg psql -U postgres -Atqc "$1"; }

# pit, from its release, with the checksum.
PIT_VER=0.3.1
curl -fsSL -o "$WORK/pit.tgz" "https://github.com/pitcrew-ci/pit/releases/download/v$PIT_VER/pit_${PIT_VER}_linux_amd64.tar.gz"
curl -fsSL -o "$WORK/checksums.txt" "https://github.com/pitcrew-ci/pit/releases/download/v$PIT_VER/checksums.txt"
(cd "$WORK" && grep -E " pit_${PIT_VER}_linux_amd64\.tar\.gz\$" checksums.txt | sed "s| pit_.*| pit.tgz|" | sha256sum -c - >/dev/null)
mkdir -p "$WORK/pitbin"
tar -C "$WORK/pitbin" -xzf "$WORK/pit.tgz" pit
PIT="$WORK/pitbin/pit"
note "facts pit=$("$PIT" version 2>&1 | head -1 | tr ' ' '_')"

summary_of() {
  # The last pytest summary line and the xdist worker count line of a log.
  printf '%s workers=%s' "$(grep -E '[0-9]+ (passed|failed)' "$1" | tail -1 | tr -d '=' | tr -s ' ' | tr ' ' '_')" \
    "$(grep -oE '[0-9]+ workers' "$1" | head -1 | tr ' ' '_')"
}

# ---- sqlalchemy
sa_prep() {
  fetch_pin sqlalchemy/sqlalchemy 3aeaa68b50c695ea57644758df5c99f8ca027dd9 "$WORK/sa"
  "$PY" -m venv "$WORK/sa-ve"
  (cd "$WORK/sa" && "$WORK/sa-ve/bin/pip" install -q pytest==9.2.0 pytest-xdist==3.8.0 "psycopg[binary]==3.3.9" -e .)
}
sa_reset() {
  psql_q "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname LIKE 'test%' AND pid <> pg_backend_pid()" >/dev/null
  for d in $(psql_q "SELECT datname FROM pg_database WHERE datname LIKE 'test%'"); do psql_q "DROP DATABASE \"$d\"" >/dev/null; done
  psql_q "CREATE DATABASE test" >/dev/null
  for s in test_schema test_schema_2; do docker exec x3pg psql -U postgres -d test -qc "CREATE SCHEMA $s" >/dev/null; done
}
sa_run() {
  # sa_run <variant>
  local n=()
  if [ "$1" = xdist ]; then n=(-n 4); fi
  # shellcheck disable=SC2086
  (cd "$WORK/sa" && "$WORK/sa-ve/bin/python" -m pytest -p no:cacheprovider -q \
    --dburi "postgresql+psycopg://postgres:postgres@127.0.0.1:5432/test" "${n[@]}" \
    -k "not TwoPhaseCommit" $SA_TESTS >"$WORK/sa-$1.log" 2>&1)
}

# ---- wagtail with pytest-django
export DJANGO_SETTINGS_MODULE=wagtail.test.settings DATABASE_ENGINE=django.db.backends.postgresql \
  DATABASE_HOST=127.0.0.1 DATABASE_PORT=5432 DATABASE_USER=postgres DATABASE_PASSWORD=postgres DATABASE_NAME=x3wt
export X_TPL=x3tpl
wt_prep() {
  fetch_pin wagtail/wagtail bf14d6cb3fecb54a67d0602a8942f2e044b3c71b "$WORK/wt"
  "$PY" -m venv "$WORK/wt-ve"
  (cd "$WORK/wt" && "$WORK/wt-ve/bin/pip" install -q -e ".[testing]" "psycopg[binary]==3.3.9" pytest==9.2.0 pytest-xdist==3.8.0 pytest-django==4.14.0)
}
wt_reset() {
  "$PIT" garage pg-template drop --template "$X_TPL" >/dev/null 2>&1 || true
  psql_q "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname LIKE 'x3%' AND pid <> pg_backend_pid()" >/dev/null
  for d in $(psql_q "SELECT datname FROM pg_database WHERE datname LIKE 'x3%' OR datname LIKE 'test_x3%'"); do psql_q "DROP DATABASE \"$d\"" >/dev/null; done
}
wt_run() {
  # wt_run <variant>
  local v="$1" args=(-p no:cacheprovider -q --create-db)
  case "$v" in
    xdist) args+=(-n 4) ;;
    pgtpl)
      args=(-p no:cacheprovider -q -n 4 -p x3a_pgtpl)
      DATABASE_URL="postgres://postgres:postgres@127.0.0.1:5432/postgres" "$PIT" garage pg-template create --template "$X_TPL" \
        --migrate "DATABASE_NAME=\$PGDATABASE $WORK/wt-ve/bin/python -m django migrate --noinput >/dev/null" >"$WORK/wt-tpl.log" 2>&1 || { cat "$WORK/wt-tpl.log"; return 1; }
      DATABASE_URL="postgres://postgres:postgres@127.0.0.1:5432/postgres" "$PIT" garage pg-template clone --template "$X_TPL" --count 4 >>"$WORK/wt-tpl.log" 2>&1 || { cat "$WORK/wt-tpl.log"; return 1; }
      ;;
  esac
  # shellcheck disable=SC2086
  (cd "$WORK/wt" && PYTHONPATH="$PN_DIR" "$WORK/wt-ve/bin/python" -m pytest "${args[@]}" $WT_TESTS >"$WORK/wt-$v.log" 2>&1)
}

SA_VARS=(off xdist)
WT_VARS=(off xdist pgtpl)
if wl_on sqlalchemy; then sa_prep; fi
if wl_on wagtail; then wt_prep; fi

for r in $(seq 1 "$X_ROUNDS"); do
  if wl_on sqlalchemy; then
    for v in $(order "$r" "${SA_VARS[@]}"); do
      sa_reset
      timed "$E" "$v" sqlalchemy_ms sa_run "$v" || tail -5 "$WORK/sa-$v.log"
      if [ "$r" -eq 1 ]; then note "verify sqlalchemy $v result=$(summary_of "$WORK/sa-$v.log")"; fi
    done
  fi
  if wl_on wagtail; then
    for v in $(order "$r" "${WT_VARS[@]}"); do
      wt_reset
      timed "$E" "$v" wagtail_ms wt_run "$v" || tail -5 "$WORK/wt-$v.log"
      if [ "$r" -eq 1 ]; then
        note "verify wagtail $v head=$(head -3 "$WORK/wt-$v.log" | tr '\n' '|' | tr ' ' '_' | cut -c1-200)"
        note "verify wagtail $v result=$(summary_of "$WORK/wt-$v.log") dbs=$(psql_q "SELECT string_agg(datname, ',') FROM pg_database WHERE datname LIKE '%x3%'")"
        if [ "$v" = pgtpl ]; then note "verify pgtpl_log $(tr '\n' ' ' <"$WORK/wt-tpl.log" | tr -s ' ' | tr ' ' '_' | cut -c1-400)"; fi
      fi
    done
  fi
done
