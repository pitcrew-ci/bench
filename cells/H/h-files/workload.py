# SPDX-License-Identifier: Apache-2.0
"""Workload of h-files: small files with one fsync for each file."""
import os
import sys

FILES = int(os.environ.get("BENCH_FILES_COUNT", "20000"))
SIZE = 4096
DATA = os.path.join(os.environ["BENCH_WORK"], "data")


def run():
    block = b"x" * SIZE
    for i in range(FILES):
        fd = os.open(os.path.join(DATA, "f%06d" % i), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        try:
            os.write(fd, block)
            os.fsync(fd)
        finally:
            os.close(fd)


def verify():
    names = os.listdir(DATA)
    if len(names) != FILES:
        print("file count %d, expected %d" % (len(names), FILES), file=sys.stderr)
        return 1
    for name in names:
        if os.path.getsize(os.path.join(DATA, name)) != SIZE:
            print("wrong size: " + name, file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run()
    else:
        sys.exit(verify())
