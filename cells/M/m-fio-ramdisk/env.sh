# shellcheck shell=bash
# Shared settings of the hooks of m-fio-ramdisk. Source this file.
# fio comes from Homebrew (brew install fio). In the variant tmpfs, the data
# folder is the HFS+ RAM disk of pit. In the variant off, it is on the disk of
# the runner (APFS).
export BENCH_FIO_DIR="$BENCH_WORK/data/fio"
export BENCH_FIO_SIZE="${BENCH_FIO_SIZE:-256m}"
