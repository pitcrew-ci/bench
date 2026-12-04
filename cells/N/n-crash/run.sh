#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
loop=$(cat "$BENCH_WORK/crash.loop")
sectors=$(cat "$BENCH_WORK/crash.sectors")
python3 - "$BENCH_WORK/data/f" <<'PY'
import os, sys
fd = os.open(sys.argv[1], os.O_CREAT | os.O_WRONLY, 0o600)
os.write(fd, b"durable" * 1000)
os.fsync(fd)
os.close(fd)
PY
# Drop all later writes, then unmount: the page cache is lost.
# --noflush --nolockfs: a plain suspend would write the dirty data to the device.
sudo -n dmsetup suspend --noflush --nolockfs benchcrash
sudo -n dmsetup load benchcrash --table "0 $sectors flakey $loop 0 0 1 1 drop_writes"
sudo -n dmsetup resume benchcrash
sudo -n umount "$BENCH_WORK/data" || true
# Back to the normal table, mount again.
sudo -n dmsetup suspend benchcrash
sudo -n dmsetup load benchcrash --table "0 $sectors flakey $loop 0 1 0"
sudo -n dmsetup resume benchcrash
sudo -n mount /dev/mapper/benchcrash "$BENCH_WORK/data"
