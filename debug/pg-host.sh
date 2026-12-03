#!/usr/bin/env bash
# A temporary script of the branch debug/pg-host. It prints evidence for
# the diagnosis of the cell h-pg-host. Run it on a CI runner only.
set -uo pipefail
part="${1:?part}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PGBIN=$(find /usr/lib/postgresql -maxdepth 2 -name bin -type d | sort -V | tail -n 1)
BASE="${RUNNER_TEMP:?}/dbg"
mkdir -p "$BASE"
export PGUSER=bench PGPORT=54329
SCALE=10
TABLES=300

now_ms() { echo $(($(date +%s%N) / 1000000)); }

# Remove one work folder below $BASE.
clean() { rm -rf "${BASE:?}/${1:?}"; }

# Print the LD_PRELOAD value that pit gives, in the same way as the harness.
pit_preload() {
  (cd "$ROOT" && python3 -c '
import shutil, sys
from bench import pitenv
print(pitenv.capture(shutil.which("pit"), sys.argv[1])["LD_PRELOAD"])' "$BASE/pitwork")
}

# start_pg NAME ENV...: make a cluster in $BASE/NAME/data/pg and start it.
start_pg() {
  local name=$1
  shift
  D="$BASE/$name"
  PGDATA_DIR="$D/data/pg"
  mkdir -p "$D/data" "$D/rec" "$D/sock"
  export PGHOST="$D/sock"
  env "$@" "$PGBIN/initdb" -D "$PGDATA_DIR" -U bench --auth=trust >"$D/initdb.log" 2>&1
  env "$@" "$PGBIN/pg_ctl" -D "$PGDATA_DIR" -w -l "$D/postgres.log" \
    -o "-c listen_addresses= -c unix_socket_directories=$D/sock" start >/dev/null
  "$PGBIN/psql" -d postgres -q -c "CREATE DATABASE bench"
}

stop_pg() {
  "$PGBIN/pg_ctl" -D "$PGDATA_DIR" -m fast -w stop >/dev/null 2>&1
}

# workload TX: the three phases of run.sh, with a time for each phase.
workload() {
  local tx=$1 t0 t1 t2 t3
  export PGDATABASE=bench
  t0=$(now_ms)
  "$PGBIN/pgbench" -i -q -s "$SCALE" 2>/dev/null
  t1=$(now_ms)
  "$PGBIN/pgbench" -c 1 -j 1 -t "$tx" 2>/dev/null | grep -E "latency average|^tps" | tr '\n' ' '
  t2=$(now_ms)
  for i in $(seq 1 "$TABLES"); do
    "$PGBIN/psql" -q -v ON_ERROR_STOP=1 \
      -c "CREATE TABLE bench_t$i (id int PRIMARY KEY, v text)" \
      -c "CREATE INDEX bench_t${i}_v ON bench_t$i (v)"
  done
  t3=$(now_ms)
  echo
  echo "PHASES init_ms=$((t1 - t0)) pgbench_${tx}tx_ms=$((t2 - t1)) ddl_${TABLES}_tables_ms=$((t3 - t2)) total_ms=$((t3 - t0))"
  unset PGDATABASE
}

record_sums() {
  echo "  record files: $(find "$1" -name '*.rec' | wc -l)"
  cat "$1"/*.rec 2>/dev/null | awk '$1 ~ /^(fsync|fdatasync|sync_file_range|open_sync|comm)$/ {
      if ($1 == "comm") n[$2]++; else c[$1] += $2 }
    END { for (k in n) printf "  record comm %s: %d files\n", k, n[k];
          for (k in c) printf "  total %s %d\n", k, c[k] }'
}

proc_evidence() {
  local pm p
  pm=$(head -1 "$PGDATA_DIR/postmaster.pid")
  for p in $pm $(pgrep -P "$pm"); do
    echo "  pid $p ($(tr '\0' ' ' <"/proc/$p/cmdline" | cut -c1-44)):" \
      "environ_bytes=$(wc -c <"/proc/$p/environ")" \
      "non_nul_bytes=$(tr -d '\0' <"/proc/$p/environ" | wc -c)" \
      "NOSYNC_DIR_entries=$(tr '\0' '\n' <"/proc/$p/environ" | grep -c '^NOSYNC_DIR=')" \
      "LD_PRELOAD_entries=$(tr '\0' '\n' <"/proc/$p/environ" | grep -c '^LD_PRELOAD=')" \
      "libnosync_maps=$(grep -c libnosync "/proc/$p/maps")"
  done
}

case "$part" in
facts)
  echo "== runner facts"
  "$PGBIN/postgres" --version
  pit version 2>&1 | head -3
  python3 --version
  findmnt -T "$BASE" -o TARGET,SOURCE,FSTYPE,OPTIONS
  lsblk -o NAME,SIZE,ROTA,SCHED,MODEL,MOUNTPOINT 2>/dev/null | head -20
  for dev in /sys/block/sd*/queue /sys/block/nvme*/queue; do
    [ -d "$dev" ] && echo "$dev write_cache=$(cat "$dev/write_cache" 2>/dev/null) fua=$(cat "$dev/fua" 2>/dev/null)"
  done
  echo "== raw sync latency on the runner disk (1000 calls each)"
  python3 "$ROOT/debug/fsynclat.py" "$BASE" 1000
  echo "== raw sync latency on a tmpfs (1000 calls each)"
  mkdir -p "$BASE/tm" && sudo mount -t tmpfs -o size=256m,mode=1777 tmpfs "$BASE/tm"
  python3 "$ROOT/debug/fsynclat.py" "$BASE/tm" 1000
  sudo umount "$BASE/tm"
  echo "== pg_test_fsync on the runner disk"
  if [ -x "$PGBIN/pg_test_fsync" ]; then
    "$PGBIN/pg_test_fsync" -s 2 -f "$BASE/pg_test_fsync.out"
  else
    echo "pg_test_fsync is not installed"
  fi
  echo "== PostgreSQL defaults of a new cluster"
  start_pg facts DBG=1
  "$PGBIN/psql" -d bench -At -c "SELECT name || '=' || setting FROM pg_settings WHERE name IN
    ('fsync','synchronous_commit','wal_sync_method','full_page_writes','wal_level','shared_buffers',
     'checkpoint_timeout','max_wal_size','update_process_title','wal_init_zero','wal_recycle')"
  stop_pg
  clean facts
  ;;
direct)
  PRE=$(pit_preload)
  echo "LD_PRELOAD from pit: $PRE"
  for rep in 1 2; do
    for v in off nosync tmpfs; do
      name="direct-$v-$rep"
      mkdir -p "$BASE/$name/data"
      envs=(DBG=1)
      [ "$v" = nosync ] && envs=("LD_PRELOAD=$PRE" NOSYNC_MODE=skip "NOSYNC_DIR=$BASE/$name/rec")
      if [ "$v" = tmpfs ]; then
        sudo mount -t tmpfs -o size=1g,mode=1777 tmpfs "$BASE/$name/data"
      fi
      start_pg "$name" "${envs[@]}"
      echo "== direct variant=$v rep=$rep pgdata_fstype=$(findmnt -n -o FSTYPE -T "$PGDATA_DIR")"
      sync
      sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
      workload 30000
      if [ "$v" = nosync ] && [ "$rep" = 1 ]; then proc_evidence; fi
      if [ "$v" = tmpfs ]; then
        if sudo umount "$BASE/$name/data" 2>/dev/null; then
          echo "umount while the server runs: ok"
        else
          echo "umount while the server runs: FAILED (target is busy)"
        fi
      fi
      stop_pg
      if [ "$v" = nosync ]; then record_sums "$BASE/$name/rec"; fi
      if [ "$v" = tmpfs ]; then
        sudo umount "$BASE/$name/data" && echo "umount after the server stop: ok"
      fi
      clean "$name"
    done
  done
  ;;
mountpoint)
  # The harness makes only the parent folder. pit makes the mount point.
  mkdir -p "$BASE/mp"
  (cd "$ROOT" && python3 -c '
import shutil, subprocess, sys
from bench import pitenv
work = sys.argv[1]
open(work + "/tmpfs.env", "w").close()
r = subprocess.run([shutil.which("pit"), "undercut", "--profile", "fast", "--nosync", "off",
                    "--tmpfs", work + "/data:64m"], env=pitenv.base_env(work, work + "/tmpfs.env"))
print("pit exit code:", r.returncode)' "$BASE/mp")
  echo "mounted:    $(stat -c '%U:%G %a' "$BASE/mp/data") $(findmnt -n -o FSTYPE -T "$BASE/mp/data")"
  sudo umount "$BASE/mp/data"
  echo "after umount: $(stat -c '%U:%G %a' "$BASE/mp/data") $(findmnt -n -o FSTYPE -T "$BASE/mp/data")"
  if mkdir "$BASE/mp/data/pg" 2>/dev/null; then echo "the runner user can write: yes"; else echo "the runner user can write: NO"; fi
  if rmdir "$BASE/mp/data"; then echo "the runner user can remove the empty mount point: yes"; fi
  ;;
insert)
  # One INSERT in each transaction: less CPU time for each commit.
  PRE=$(pit_preload)
  printf 'INSERT INTO bench_ins (v) VALUES (:client_id);\n' >"$BASE/insert.sql"
  for rep in 1 2; do
    for v in off nosync tmpfs; do
      name="insert-$v-$rep"
      mkdir -p "$BASE/$name/data"
      envs=(DBG=1)
      [ "$v" = nosync ] && envs=("LD_PRELOAD=$PRE" NOSYNC_MODE=skip "NOSYNC_DIR=$BASE/$name/rec")
      if [ "$v" = tmpfs ]; then
        sudo mount -t tmpfs -o size=1g,mode=1777 tmpfs "$BASE/$name/data"
      fi
      start_pg "$name" "${envs[@]}"
      "$PGBIN/psql" -d bench -q -c "CREATE TABLE bench_ins (id bigserial PRIMARY KEY, v int)"
      sync
      sudo sh -c 'echo 3 > /proc/sys/vm/drop_caches'
      t0=$(now_ms)
      tps=$("$PGBIN/pgbench" -d bench -n -f "$BASE/insert.sql" -c 1 -j 1 -t 30000 2>/dev/null | grep -E "^tps")
      t1=$(now_ms)
      echo "== insert variant=$v rep=$rep data_fstype=$(findmnt -n -o FSTYPE -T "$PGDATA_DIR") insert_30000tx_ms=$((t1 - t0)) $tps"
      stop_pg
      if [ "$v" = tmpfs ]; then sudo umount "$BASE/$name/data"; fi
      clean "$name"
    done
  done
  ;;
strace)
  command -v strace >/dev/null || sudo apt-get install -y -q strace >/dev/null 2>&1
  strace -V | head -1
  PRE=$(pit_preload)
  for v in off nosync; do
    name="strace-$v"
    D="$BASE/$name"
    PGDATA_DIR="$D/data/pg"
    mkdir -p "$D/data" "$D/rec" "$D/sock"
    export PGHOST="$D/sock"
    "$PGBIN/initdb" -D "$PGDATA_DIR" -U bench --auth=trust >"$D/initdb.log" 2>&1
    sargs=()
    [ "$v" = nosync ] && sargs=(-E "LD_PRELOAD=$PRE" -E NOSYNC_MODE=skip -E "NOSYNC_DIR=$D/rec")
    strace -f -qq -o "$D/strace.out" \
      -e trace=fsync,fdatasync,sync_file_range,sync,syncfs,msync,openat,open \
      "${sargs[@]}" "$PGBIN/postgres" -D "$PGDATA_DIR" -c listen_addresses= \
      -c "unix_socket_directories=$D/sock" >"$D/postgres.log" 2>&1 &
    spid=$!
    for _ in $(seq 1 100); do
      "$PGBIN/pg_isready" -q -d postgres && break
      sleep 0.1
    done
    "$PGBIN/psql" -d postgres -q -c "CREATE DATABASE bench"
    TABLES=30 workload 3000
    stop_pg
    wait "$spid"
    echo "== strace variant=$v (3000 transactions, 30 tables): system calls of all server processes"
    for call in fsync fdatasync sync_file_range sync syncfs msync; do
      echo "  $call calls: $(grep -c -E "^[0-9]+ +$call\(" "$D/strace.out")"
    done
    echo "  open or openat with O_SYNC or O_DSYNC: $(grep -c -E 'O_D?SYNC' "$D/strace.out")"
    echo "  open or openat of a .rec file: $(grep -c '\.rec"' "$D/strace.out")"
    echo "  failed open or openat of a .rec file: $(grep '\.rec"' "$D/strace.out" | grep -c ' = -1 ')"
    grep '\.rec"' "$D/strace.out" | head -8 | sed 's/^/    /'
    if [ "$v" = nosync ]; then record_sums "$D/rec"; fi
    clean "$name"
  done
  ;;
records)
  PRE=$(pit_preload)
  git clone -q --depth 1 --branch v0.1.0 https://github.com/pitcrew-ci/libnosync "$BASE/libnosync"
  (cd "$BASE/libnosync" && python3 - <<'PY'
import os
p = "src/nosync_common.h" if os.path.exists("src/nosync_common.h") else "src/nosync.c"
s = open(p).read()
old = '''	const char *d = getenv("NOSYNC_DIR");
	recdir = (d && d[0]) ? d : NULL;'''
new = '''	static char recdir_buf[PATH_MAX];
	const char *d = getenv("NOSYNC_DIR");
	if (d && d[0] && strlen(d) < sizeof(recdir_buf)) {
		strcpy(recdir_buf, d);
		recdir = recdir_buf;
	} else {
		recdir = NULL;
	}'''
assert old in s
open(p, "w").write(s.replace(old, new))
PY
  ) && (cd "$BASE/libnosync" && bash scripts/build.sh "$BASE/libnosync-patched.so")
  for lib in "$PRE" "$BASE/libnosync-patched.so"; do
    for mode in count skip; do
      name="records-$mode"
      start_pg "$name" "LD_PRELOAD=$lib" "NOSYNC_MODE=$mode" "NOSYNC_DIR=$BASE/$name/rec"
      echo "== records lib=$(basename "$lib") mode=$mode"
      TABLES=30 workload 3000
      stop_pg
      record_sums "$BASE/$name/rec"
      clean "$name"
    done
  done
  ;;
harness)
  kind="${2:?kind}"
  out="$BASE/harness-$kind"
  [ "$kind" = fixed ] && export BENCH_DEBUG_STOP_HOOK=1
  (cd "$ROOT" && python3 -m bench run --cell cells/H/h-pg-host --out "$out" \
    --campaign debug --window 0 --job-index 1)
  echo "harness exit code: $?"
  echo "== tmpfs mounts that remain after the harness"
  findmnt -t tmpfs -o TARGET,SIZE | grep bench || echo "none"
  echo "== harness results ($kind)"
  python3 - "$out" <<'PY'
import json
import sys

out = sys.argv[1]
job = json.load(open(out + "/job.json"))
print("fsync_rate start=%.0f end=%.0f calls/s" % (job["fsync_rate_start"], job["fsync_rate_end"]))
for line in open(out + "/bench.otlp.jsonl"):
    for rs in json.loads(line)["resourceSpans"]:
        for ss in rs["scopeSpans"]:
            for s in ss["spans"]:
                a = {x["key"].split(".")[-1]: list(x["value"].values())[0] for x in s["attributes"]}
                d = (int(s["endTimeUnixNano"]) - int(s["startTimeUnixNano"])) / 1e9
                print("  %-7s warmup=%-5s status=%s time=%.2f s nosync_calls=%s"
                      % (a["variant"], a["warmup"], a["status"], d, a["nosync_calls"]))
PY
  ;;
esac
