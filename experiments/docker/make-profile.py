#!/usr/bin/env python3
"""Make the nosync seccomp profile from the default Docker profile.

The sync system calls return 0 with no work (SCMP_ACT_ERRNO, errnoRet 0).
The script removes the sync calls from the other rules first, so that one
rule only covers them.
Usage: make-profile.py <default.json> <out.json>
"""
import json
import sys

SYNC = ["fsync", "fdatasync", "syncfs", "sync", "sync_file_range", "msync"]


def main(src, dst):
    with open(src, encoding="utf-8") as fh:
        prof = json.load(fh)
    rules = []
    for rule in prof["syscalls"]:
        names = [n for n in rule.get("names", []) if n not in SYNC]
        if not names:
            continue
        rule["names"] = names
        rules.append(rule)
    rules.insert(0, {"names": SYNC, "action": "SCMP_ACT_ERRNO", "errnoRet": 0})
    prof["syscalls"] = rules
    with open(dst, "w", encoding="utf-8") as fh:
        json.dump(prof, fh, indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
