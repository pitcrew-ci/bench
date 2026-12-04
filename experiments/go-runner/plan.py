#!/usr/bin/env python3
"""Make the job matrix of experiments-go-runner.yml.

Usage: plan.py <experiments: JSON list or "all"> <jobs: JSON list of numbers>
Prints one line: matrix=<JSON object with an include list>.
"""
import json
import sys

ALL = [
    "x-go-testcache-mtime", "x-go-gc", "x-go-test-nodwarf", "x-go-cgo-linker",
    "x-apt-lean", "x-writeback", "x-thp-always", "x-zram-swappiness",
    "x-zlib-ng-toolcache", "x-arm-runner", "x-win-devdrive",
]
X64, ARM, WIN = "ubuntu-24.04", "ubuntu-24.04-arm", "windows-2025"


def entries(exp, job):
    if exp == "x-arm-runner":
        return [{"exp": exp, "job": job, "runner": X64, "variant": "off"},
                {"exp": exp, "job": job, "runner": ARM, "variant": "arm"}]
    if exp == "x-zlib-ng-toolcache":
        return [{"exp": exp, "job": job, "runner": ARM if job == 3 else X64, "variant": ""}]
    if exp == "x-win-devdrive":
        return [{"exp": exp, "job": job, "runner": WIN, "variant": ""}]
    return [{"exp": exp, "job": job, "runner": X64, "variant": ""}]


def main(want, jobs):
    exps = ALL if want.strip() == "all" else [e for e in json.loads(want) if e in ALL]
    include = [e for exp in exps for job in json.loads(jobs) for e in entries(exp, int(job))]
    print("matrix=" + json.dumps({"include": include}, separators=(",", ":")))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
