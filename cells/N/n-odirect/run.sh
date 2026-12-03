#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
fio_run() {
  local start end
  start=$(date +%s.%N)
  fio --name=w --filename="$BENCH_WORK/data/fio.bin" --size=256m --bs=4k --rw=write --direct=1 --fsync=1 \
    --ioengine=psync --output-format=terse > /dev/null
  end=$(date +%s.%N)
  python3 -c "print(round($end - $start, 2))"
}
case "$BENCH_VARIANT" in
  fio)
    plain=$(env -u LD_PRELOAD -u NOSYNC_MODE -u NOSYNC_DIR bash -c "$(declare -f fio_run); BENCH_WORK='$BENCH_WORK' fio_run")
    rm -f "$BENCH_WORK/data/fio.bin"
    preload=$(fio_run)
    echo "fio_without_nosync_s=$plain fio_with_nosync_s=$preload" > "$BENCH_RUN_DIR/result.txt"
    ;;
  mysql-odirect-tmpfs)
    docker rm -f bench-odirect > /dev/null 2>&1 || true
    docker run -d --name bench-odirect --tmpfs /var/lib/mysql -e MYSQL_ALLOW_EMPTY_PASSWORD=1 \
      "$(image_ref mysql)" --innodb-flush-method=O_DIRECT > /dev/null
    state=unknown
    for _ in $(seq 1 60); do
      if docker logs bench-odirect 2>&1 | grep -q 'ready for connections.*port: 3306'; then
        state=started
        break
      fi
      if [ "$(docker inspect -f '{{.State.Running}}' bench-odirect)" != true ]; then
        state=stopped
        break
      fi
      sleep 2
    done
    line=$(docker logs bench-odirect 2>&1 | grep -iE 'error|\[Warning\].*(direct|tmpfs)' | tail -n 1 || true)
    echo "kernel=$(uname -r) mysql_state=$state last_error_line=$line" > "$BENCH_RUN_DIR/result.txt"
    ;;
esac
note "n-odirect $BENCH_VARIANT: $(cat "$BENCH_RUN_DIR/result.txt")"
