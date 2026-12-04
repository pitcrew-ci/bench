#!/usr/bin/env python3
"""Run a command with a seccomp filter that turns the sync calls into no-ops.

The filter allows all calls. Only fsync, fdatasync, syncfs, sync,
sync_file_range and msync return 0 at once (SCMP_ACT_ERRNO with errno 0).
Child processes keep the filter.
Usage: nosync-wrap.py <command> [args ...]
Needs the python3-seccomp package (libseccomp).
"""
import os
import sys

import seccomp

SYNC = ["fsync", "fdatasync", "syncfs", "sync", "sync_file_range", "msync"]


def main(argv):
    flt = seccomp.SyscallFilter(defaction=seccomp.ALLOW)
    for name in SYNC:
        flt.add_rule(seccomp.ERRNO(0), name)
    flt.load()
    os.execvp(argv[0], argv)


if __name__ == "__main__":
    main(sys.argv[1:])
