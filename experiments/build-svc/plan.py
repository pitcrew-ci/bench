#!/usr/bin/env python3
"""Make the job matrix of experiments-build-svc.yml.

Usage: plan.py '<JSON list of experiment ids or "all">' <rounds> <jobs>
Prints two lines for $GITHUB_OUTPUT: main=<matrix> and cache=<matrix>.
"""
import json
import sys

X64 = "ubuntu-24.04"
ARM = "ubuntu-24.04-arm"
# id -> list of (script, argument, runner label, rounds or None for the input value)
ENTRIES = {
    "x-buildx-load": [("x-buildx-load.sh", "", X64, None)],
    "x-image-prepull-bg": [("x-image-prepull-bg.sh", "pg-redis", X64, None),
                           ("x-image-prepull-bg.sh", "mysql-es", X64, None)],
    # QEMU builds are slow: at most 3 rounds in the x64 jobs.
    "x-multiarch-native": [("x-multiarch-native.sh", "go x64", X64, "3"),
                           ("x-multiarch-native.sh", "py x64", X64, "3"),
                           ("x-multiarch-native.sh", "go arm", ARM, None),
                           ("x-multiarch-native.sh", "py arm", ARM, None)],
    "x-cache-mount-inject": [("x-cache-mount-inject.sh", "", X64, None)],
    "x-buildkit-hostcache-bridge": [("x-buildkit-hostcache-bridge.sh", "", X64, None)],
    "x-copy-link": [("x-copy-link.sh", "", X64, None)],
    "x-compose-bake": [("x-compose-bake.sh", "", X64, None)],
    "x-db-coldstart": [("x-db-coldstart.sh", "", X64, None)],
}
CACHE = "x-buildkit-cache-backend"
SCENARIOS = ["nochange", "src", "dep"]


def main(want, rounds, jobs):
    ids = list(ENTRIES) + [CACHE] if want.strip() == "all" else json.loads(want)
    unknown = [i for i in ids if i not in ENTRIES and i != CACHE]
    if unknown:
        sys.exit("unknown experiment ids: %s" % unknown)
    main_rows, cache_rows = [], []
    for job in range(1, int(jobs) + 1):
        for exp in ids:
            if exp == CACHE:
                for sc in SCENARIOS:
                    cache_rows.append({"exp": exp, "arg": sc, "job": job, "rounds": rounds})
                continue
            for script, arg, label, r in ENTRIES[exp]:
                main_rows.append({"exp": exp, "script": script, "arg": arg, "os": label,
                                  "job": job, "rounds": str(min(int(rounds), int(r))) if r else rounds,
                                  "slug": (exp + "-" + arg.replace(" ", "-")).rstrip("-")})
    print("main=" + json.dumps({"include": main_rows} if main_rows else {}, separators=(",", ":")))
    print("cache=" + json.dumps({"include": cache_rows} if cache_rows else {}, separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
