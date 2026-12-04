#!/usr/bin/env python3
"""Aggregate the X5 result files into a Markdown table.

Input: result files of the jobs (lines: exp <id> <variant> <metric>=<value>).
Each file is one job. For each (exp, metric, variant) the table shows the n of each job,
the pooled median, the median of the gains of the jobs against the variant "off" in the
same job, and the lowest and the highest job gain.
Usage: aggregate.py <results.txt> [more files ...]
"""
import statistics
import sys
from collections import defaultdict


def main(paths):
    jobs = defaultdict(lambda: defaultdict(list))  # (exp, metric, variant) -> file -> values
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                p = line.split()
                if len(p) == 4 and p[0] == "exp" and "=" in p[3]:
                    metric, value = p[3].split("=", 1)
                    try:
                        jobs[(p[1], metric, p[2])][path].append(float(value))
                    except ValueError:
                        pass
    out = ["| exp | metric | variant | n per job | median | gain per job | median gain |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for key in sorted(jobs):
        exp, metric, variant = key
        per = jobs[key]
        pooled = [v for vals in per.values() for v in vals]
        gains = []
        base = jobs.get((exp, metric, "off"), {})
        if variant != "off":
            for path, vals in sorted(per.items()):
                b = base.get(path)
                if b and statistics.median(b):
                    gains.append((statistics.median(vals) - statistics.median(b)) / statistics.median(b) * 100)
        ns = ",".join(str(len(per[k])) for k in sorted(per))
        g = ", ".join(f"{x:+.0f} %" for x in gains)
        mg = f"{statistics.median(gains):+.1f} %" if gains else ""
        out.append(f"| {exp} | {metric} | {variant} | {ns} | {statistics.median(pooled):.0f} | {g} | {mg} |")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1:])
