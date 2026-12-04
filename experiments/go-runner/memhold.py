#!/usr/bin/env python3
"""Hold anonymous memory, as service containers do, for x-zram-swappiness.

Usage: memhold.py <megabytes> <ready-file>
The memory is filled with bytes of system programs, so that it compresses
like real program data (not zeros, not random bytes). Each second the
process reads 5 % of its pages again, as a running service does.
"""
import glob
import mmap
import os
import random
import sys
import time

PAGE = 4096


def pattern(size):
    buf = bytearray()
    for path in sorted(glob.glob("/usr/bin/*")):
        if len(buf) >= size:
            break
        try:
            if os.path.isfile(path) and not os.path.islink(path):
                with open(path, "rb") as fh:
                    buf += fh.read(size - len(buf))
        except OSError:
            continue
    return bytes(buf)


def main():
    mb, ready = int(sys.argv[1]), sys.argv[2]
    size = mb * 1024 * 1024
    tile = pattern(64 * 1024 * 1024)
    mem = mmap.mmap(-1, size, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
    for off in range(0, size, len(tile)):
        n = min(len(tile), size - off)
        mem[off:off + n] = tile[:n]
    with open(ready, "w", encoding="utf-8") as fh:
        fh.write(str(mb))
    pages = size // PAGE
    rnd = random.Random(1)
    while True:
        total = 0
        for _ in range(pages // 20):
            total += mem[rnd.randrange(pages) * PAGE]
        time.sleep(1)


if __name__ == "__main__":
    main()
