#!/usr/bin/env python3
"""Aggregate the X4 keep-check artifacts.

Usage: agg.py <dir> [--md] [--notes]
<dir> holds one directory per artifact (gh run download), each with kc-results.txt.
Each result line is: exp <id> <variant> <metric>=<value>
Default output: one text line per (id, metric, variant) with n, median, min, max,
the change of the median against the "off" variant ("single" for the k8 overlap check), and the median of each job.
--md prints a Markdown table instead. --notes adds the note lines.
"""
import collections
import glob
import os
import statistics
import sys


def load(root):
    data = collections.defaultdict(list)
    perjob = collections.defaultdict(lambda: collections.defaultdict(list))
    notes = []
    for f in sorted(glob.glob(os.path.join(root, "*", "kc-results.txt"))):
        job = os.path.basename(os.path.dirname(f))
        with open(f) as fh:
            for line in fh:
                p = line.split()
                if len(p) == 4 and p[0] == "exp" and "=" in p[3]:
                    m, v = p[3].split("=", 1)
                    try:
                        val = float(v)
                    except ValueError:
                        continue
                    data[(p[1], m, p[2])].append(val)
                    perjob[(p[1], m, p[2])][job].append(val)
                elif p and p[0] == "note":
                    notes.append(job + ": " + " ".join(p[1:]))
    return data, perjob, notes


def change(data, key):
    e, m, v = key
    base = data.get((e, m, "off")) or data.get((e, m, "single"))
    if not base or v in ("off", "single"):
        return None
    b = statistics.median(base)
    if not b:
        return None
    return (statistics.median(data[key]) - b) / b * 100


def main():
    root = sys.argv[1]
    md = "--md" in sys.argv
    data, perjob, notes = load(root)
    if md:
        print("| id | metric | variant | n | median off | median variant | change | job medians |")
        print("|---|---|---|---|---|---|---|---|")
    for k in sorted(data):
        e, m, v = k
        vals = data[k]
        med = statistics.median(vals)
        base = data.get((e, m, "off")) or data.get((e, m, "single"))
        c = change(data, k)
        cs = "" if c is None else "%+.1f%%" % c
        jm = " ".join("%g" % statistics.median(x) for x in perjob[k].values())
        if md:
            if v in ("off", "single"):
                continue
            bs = "%g" % statistics.median(base) if base else ""
            print(f"| {e} | {m} | {v} | {len(vals)} | {bs} | {med:g} | {cs} | {jm} |")
        else:
            print(f"{e:36s} {m:18s} {v:14s} n={len(vals):3d} med={med:10g} "
                  f"min={min(vals):g} max={max(vals):g} {cs:8s} jobs[{jm}]")
    if "--notes" in sys.argv:
        print("\n".join(notes))


if __name__ == "__main__":
    main()
