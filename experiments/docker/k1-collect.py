#!/usr/bin/env python3
"""K1: read the times of the step "Initialize containers" from job logs.

Input: job log files of the k1-* jobs (gh api repos/O/R/actions/jobs/ID/logs).
Output: result lines for summary.py, one set per job:
  exp k1-<preset>-<label> <variant> init_ms=...            step start to "healthy"
  exp k1-<preset>-<label> <variant> create_to_healthy_ms=... docker create to "healthy"
  exp k1-<preset>-<label> <variant> wait_ms=...            "Waiting for all services" to "healthy"
  exp k1-<preset>-<label> <variant> polls=...              runner checks with status "starting"
and the lines that k1-probe.sh printed (step_gap_ms, healthy_ms, first_query_ok).
Usage: k1-collect.py <log> [more logs ...]
"""
import re
import sys
from datetime import datetime

TS = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\.(\d+)Z (.*)$")


def ms(stamp, frac):
    return datetime.fromisoformat(stamp + "+00:00").timestamp() * 1000 + int((frac + "000000")[:6]) / 1000


def parse(path):
    t_check = t_create = t_wait = t_healthy = None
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
            elif "/usr/bin/docker create " in text and "--health-cmd" in text:
                t_create = t
            elif "##[group]Waiting for all services to be ready" in text:
                t_wait = t
            elif re.search(r" service is starting, waiting \d+ seconds", text):
                polls += 1
            elif text.endswith(" service is healthy."):
                t_healthy = t
            elif text.startswith("note k1 label="):
                meta = dict(kv.split("=", 1) for kv in text.split()[2:] if "=" in kv)
            elif text.startswith("exp k1-"):
                probe.append(text)
    if not meta or None in (t_check, t_create, t_wait, t_healthy):
        print(f"note k1-collect skipped {path}: incomplete log", file=sys.stderr)
        return []
    exp = f"k1-{meta['preset']}-{meta['label']}"
    v = meta["variant"]
    out = [
        f"exp {exp} {v} init_ms={t_healthy - t_check:.0f}",
        f"exp {exp} {v} create_to_healthy_ms={t_healthy - t_create:.0f}",
        f"exp {exp} {v} wait_ms={t_healthy - t_wait:.0f}",
        f"exp {exp} {v} polls={polls}",
    ]
    return out + probe


def main(paths):
    for p in paths:
        for line in parse(p):
            print(line)


if __name__ == "__main__":
    main(sys.argv[1:])
