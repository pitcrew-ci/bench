#!/usr/bin/env bash
# shellcheck source=/dev/null
source "$BENCH_CELL_DIR/../common/hooks.sh"
# A 256 MB file, a loop device, a dm-flakey device and an ext4 file system.
sudo -n modprobe dm-flakey || { echo "no dm-flakey" >&2; exit 3; }
img="$BENCH_WORK/crash.img"
truncate -s 256M "$img"
loop=$(sudo -n losetup -f --show "$img")
echo "$loop" > "$BENCH_WORK/crash.loop"
sectors=$(sudo -n blockdev --getsz "$loop")
echo "$sectors" > "$BENCH_WORK/crash.sectors"
sudo -n dmsetup create benchcrash --table "0 $sectors flakey $loop 0 1 0"
sudo -n mkfs.ext4 -q /dev/mapper/benchcrash
mkdir -p "$BENCH_WORK/data"
sudo -n mount /dev/mapper/benchcrash "$BENCH_WORK/data"
sudo -n chown "$(id -u):$(id -g)" "$BENCH_WORK/data"
