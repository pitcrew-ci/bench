#!/usr/bin/env python3
"""Summarize X1 result lines into a Markdown table.

Input lines: exp <id> <variant> <metric>=<value>
Output: one row per (id, metric, variant) with n, median, min, max,
and the change of the median against the variant "off".
Usage: summary.py <results.txt> [more files ...]
"""
import statistics
import sys
from collections import defaultdict


def main(paths):
    data = defaultdict(list)
    notes = []
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) == 4 and parts[0] == "exp" and "=" in parts[3]:
                    metric, value = parts[3].split("=", 1)
                    try:
                        data[(parts[1], metric, parts[2])].append(float(value))
                    except ValueError:
                        continue
                elif parts and parts[0] == "note":
                    notes.append(" ".join(parts[1:]))
    out = ["| exp | metric | variant | n | median | min | max | vs off |",
           "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for key in sorted(data):
        exp, metric, variant = key
        vals = data[key]
        med = statistics.median(vals)
        base = data.get((exp, metric, "off"))
        delta = ""
        if base and variant != "off":
            bmed = statistics.median(base)
            if bmed:
                delta = f"{(med - bmed) / bmed * 100:+.1f} %"
        out.append(f"| {exp} | {metric} | {variant} | {len(vals)} | {med:g} | "
                   f"{min(vals):g} | {max(vals):g} | {delta} |")
    if notes:
        out.append("")
        out.append("Notes:")
        out.append("")
        for n in notes:
            out.append(f"- `{n}`")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1:])
