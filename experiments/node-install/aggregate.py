#!/usr/bin/env python3
"""Aggregate the X7 result files into Markdown tables.

Input: result files of the jobs (lines: exp <id> <variant> <metric>=<value>, and notes).
Each file is one job. The note "facts runner_label=LABEL project=NAME" names the label and
the project. A note "job x7-prep ..." marks a prep job.

For each label and project, each comparison gives: the pooled median and the IQR (Q1 to Q3)
of the base and of the variant, n, the gain of the pooled medians, the gain in each job
(the job median of the variant against the job median of the base), and a verdict:
  SHIP   the variant median is lower, the IQRs do not overlap (variant Q3 < base Q1),
         and the gain in each job is negative
  NO     the variant median is equal or higher, or the variant has no sample
  MAYBE  all other cases: lower, but inside the spread, not lower in each job, or n < 5
A change inside the spread is not a SHIP.
Usage: aggregate.py <results.txt> [more files ...]
"""
import re
import statistics
import sys
from collections import defaultdict

# (variant, metric of the variant, base, metric of the base, text)
COMPARE = [
    ("npm-quiet", "install_ms", "npm", "install_ms", "quiet settings, install"),
    ("npm-quiet", "total_ms", "npm", "total_ms", "quiet settings, total"),
    ("pnpm", "install_ms", "npm", "install_ms", "pnpm, install"),
    ("pnpm", "test_ms", "npm", "test_ms", "pnpm, project command"),
    ("pnpm", "total_ms", "npm", "total_ms", "pnpm, total"),
    ("bun", "install_ms", "npm", "install_ms", "bun, install"),
    ("bun", "test_ms", "npm", "test_ms", "bun, project command"),
    ("bun", "total_ms", "npm", "total_ms", "bun, total"),
    ("nm", "total_ms", "npm", "total_ms", "node_modules hit, total"),
    ("ncc-cold", "test_ms", "nm", "test_ms", "compile cache cold against none, command"),
    ("ncc-kept", "test_ms", "ncc-cold", "test_ms", "compile cache kept against cold, command"),
    ("ncc-kept", "total_ms", "nm", "test_ms", "compile cache kept with its restore against none"),
]


def load(paths):
    jobs = []
    for path in paths:
        job = {"path": path, "label": "unknown", "project": "unknown", "prep": False,
               "m": defaultdict(list), "notes": []}
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                p = line.split()
                if len(p) == 4 and p[0] == "exp" and "=" in p[3]:
                    metric, value = p[3].split("=", 1)
                    try:
                        job["m"][(p[2], metric)].append(float(value))
                    except ValueError:
                        pass
                elif p[:1] == ["note"]:
                    text = line[5:].strip()
                    m = re.search(r"facts runner_label=(\S+) project=(\S+)", text)
                    if m:
                        job["label"], job["project"] = m.group(1), m.group(2)
                    if text.startswith("job x7-prep"):
                        job["prep"] = True
                    if text.startswith(("verify", "fail", "budget", "variants")):
                        job["notes"].append(text)
        jobs.append(job)
    return jobs


def q(vals):
    if len(vals) < 2:
        return vals[0], vals[0]
    a = statistics.quantiles(vals, n=4, method="inclusive")
    return a[0], a[2]


def sec(ms):
    return "%.1f s" % (ms / 1000)


def verdict(bv, vv, job_gains):
    if not vv:
        return "NO (n = 0)"
    mb, mv = statistics.median(bv), statistics.median(vv)
    if mv >= mb:
        return "NO"
    if min(len(bv), len(vv)) < 5:
        return "MAYBE (n < 5)"
    if q(vv)[1] < q(bv)[0] and job_gains and all(g < 0 for g in job_gains):
        return "SHIP"
    return "MAYBE"


def table(group):
    out = ["| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Job gains | Verdict |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for v, vm, b, bm, text in COMPARE:
        bv = [x for j in group for x in j["m"].get((b, bm), [])]
        vv = [x for j in group for x in j["m"].get((v, vm), [])]
        if not bv:
            continue
        gains = []
        for j in group:
            jb, jv = j["m"].get((b, bm)), j["m"].get((v, vm))
            if jb and jv:
                gains.append((statistics.median(jv) - statistics.median(jb)) / statistics.median(jb) * 100)
        bq = q(bv)
        bcell = "%s (%s to %s)" % (sec(statistics.median(bv)), sec(bq[0]), sec(bq[1]))
        if vv:
            vq = q(vv)
            vcell = "%s (%s to %s)" % (sec(statistics.median(vv)), sec(vq[0]), sec(vq[1]))
            gain = "%+.1f %%" % ((statistics.median(vv) - statistics.median(bv)) / statistics.median(bv) * 100)
        else:
            vcell, gain = "none", ""
        jg = ", ".join("%+.0f" % g for g in gains)
        out.append("| %s | %s | %s | %d, %d | %s | %s | %s |" % (
            text, bcell, vcell, len(bv), len(vv), gain, jg, verdict(bv, vv, gains)))
    return out


def parts(group):
    variants = sorted({k[0] for j in group for k in j["m"]})
    out = ["| Variant | Restore | Restored MB | Install | Command | Total | n |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for v in variants:
        def med(metric, scale=1.0, fmt=sec):
            vals = [x for j in group for x in j["m"].get((v, metric), [])]
            return fmt(statistics.median(vals) * scale) if vals else ""
        n = sum(len(j["m"].get((v, "total_ms"), [])) for j in group)
        out.append("| %s | %s | %s | %s | %s | %s | %d |" % (
            v, med("restore_ms"), med("restore_bytes", 1 / 1e6, lambda x: "%.0f" % x),
            med("install_ms"), med("test_ms"), med("total_ms"), n))
    return out


def main(paths):
    jobs = load(paths)
    out = []
    keys = sorted({(j["label"], j["project"]) for j in jobs})
    for label, project in keys:
        run = [j for j in jobs if (j["label"], j["project"]) == (label, project) and not j["prep"]]
        prep = [j for j in jobs if (j["label"], j["project"]) == (label, project) and j["prep"]]
        out.append("### %s, %s (%d run jobs)" % (project, label, len(run)))
        out.append("")
        if run:
            out += table(run)
            out.append("")
            out += parts(run)
            out.append("")
        for j in prep:
            cold = ", ".join("%s %s" % (v, sec(x[0])) for (v, m), x in sorted(j["m"].items()) if m == "cold_install_ms")
            chk = ", ".join("%s %s" % (v, sec(x[0])) for (v, m), x in sorted(j["m"].items()) if m == "check_ms")
            out.append("Prep, n = 1: install with an empty cache: %s. First command: %s." % (cold, chk))
            out.append("")
        for j in prep + run:
            for t in j["notes"]:
                if t.startswith(("verify fair", "verify lock", "fail", "budget", "verify pnpm", "verify bun", "verify fair", "verify ncc", "verify nm")):
                    out.append("- %s" % t)
        out.append("")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1:])
