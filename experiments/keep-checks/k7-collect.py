#!/usr/bin/env python3
"""K7: read the times of the step "Initialize containers" from job logs.

Input: job log files of the k7 jobs (gh api repos/O/R/actions/jobs/ID/logs).
Output: result lines, one set per job:
  exp k7-<db> <variant> init_ms=...           step start to "healthy" (pull time inside)
  exp k7-<db> <variant> pull_ms=...           "docker pull" to "docker create"
  exp k7-<db> <variant> create_to_healthy_ms=...
  exp k7-<db> <variant> polls=...             runner checks with status "starting"
and the lines that k7-probe.sh printed.
Usage: k7-collect.py <log> [more logs ...]
"""
import re
import sys
from datetime import datetime

TS = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\.(\d+)Z (.*)$")


def ms(stamp, frac):
    return datetime.fromisoformat(stamp + "+00:00").timestamp() * 1000 + int((frac + "000000")[:6]) / 1000


def parse(path):
    t_check = t_pull = t_create = t_healthy = None
    polls = 0
    meta = {}
    probe = []
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = TS.match(line.rstrip("\n"))
            if not m:
                continue
            t = ms(m.group(1), m.group(2))
            text = m.group(3)
            if t_check is None and "##[group]Checking docker version" in text:
                t_check = t
            elif t_pull is None and "##[command]/usr/bin/docker " in text and " pull " in text:
                t_pull = t
            elif t_create is None and "/usr/bin/docker create " in text and "--health-cmd" in text:
                t_create = t
            elif re.search(r" service is starting, waiting \d+ seconds", text):
                polls += 1
            elif text.endswith(" service is healthy."):
                t_healthy = t
            elif text.startswith("note k7 db="):
                meta = dict(kv.split("=", 1) for kv in text.split()[2:] if "=" in kv)
            elif text.startswith("exp k7-"):
                probe.append(text)
    if not meta or None in (t_check, t_pull, t_create, t_healthy):
        print(f"note k7-collect skipped {path}: incomplete log", file=sys.stderr)
        return []
    exp = f"k7-{meta['db']}"
    v = meta["variant"]
    return [
        f"exp {exp} {v} init_ms={t_healthy - t_check:.0f}",
        f"exp {exp} {v} pull_ms={t_create - t_pull:.0f}",
        f"exp {exp} {v} create_to_healthy_ms={t_healthy - t_create:.0f}",
        f"exp {exp} {v} polls={polls}",
    ] + probe


def main(paths):
    for p in paths:
        for line in parse(p):
            print(line)


if __name__ == "__main__":
    main(sys.argv[1:])
