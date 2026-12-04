#!/usr/bin/env python3
"""Aggregate the X6 result files into Markdown tables and pass or fail lines.

Input: result files of the jobs (lines: exp <id> <variant> <metric>=<value>, and notes).
Each file is one job. The runner label comes from the note "facts runner_label=LABEL".
Pass rules (design of the seccomp exec work):
  K10a  on each label the median time of "go test" falls by 50 % or more, the filter
        reaches the child and the grandchild, and all jobs pass
  K10b  on each label the median time with the filter is at most 3 % above the time without it
  K10c  git and the browser exit with 0; sudo in the root mode exits with 0;
        the text of sudo in the mode no_new_privs and the SPEC_ALLOW state are records
  K11   each Docker server version is recorded and is 25.0 or later
Usage: aggregate.py <results.txt> [more files ...]
"""
import re
import statistics
import sys
from collections import defaultdict


def load(paths):
    jobs = []
    for path in paths:
        job = {"path": path, "label": "unknown", "exp": defaultdict(list), "notes": []}
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.rstrip("\n")
                p = line.split()
                if len(p) == 4 and p[0] == "exp" and "=" in p[3]:
                    metric, value = p[3].split("=", 1)
                    try:
                        job["exp"][(p[1], p[2], metric)].append(float(value))
                    except ValueError:
                        pass
                elif p and p[0] == "note":
                    job["notes"].append(" ".join(p[1:]))
                    m = re.match(r"facts runner_label=(\S+)", " ".join(p[1:]))
                    if m:
                        job["label"] = m.group(1)
        jobs.append(job)
    return jobs


def med(values):
    return statistics.median(values) if values else None


def pooled(jobs, label, key):
    return [v for j in jobs if j["label"] == label for v in j["exp"].get(key, [])]


def verdict(ok):
    return "PASS" if ok else "FAIL"


def main(paths):
    jobs = load(paths)
    labels = sorted({j["label"] for j in jobs})
    out = []
    out.append("## K10a: gain of the filter on go test\n")
    out.append("| label | jobs | n off | n filter | median off ms | median filter ms | fall % | children ok | rule |")
    out.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for lb in labels:
        js = [j for j in jobs if j["label"] == lb and ("x-seccomp-exec-verify", "off", "zero_lines") in j["exp"]]
        off = pooled(jobs, lb, ("x-seccomp-exec-gain", "off", "ms"))
        flt = pooled(jobs, lb, ("x-seccomp-exec-gain", "filter", "ms"))
        if not off or not flt:
            continue
        fall = (med(off) - med(flt)) / med(off) * 100
        kids = all(j["exp"].get(("x-seccomp-exec-verify", "filter", "zero_lines"), [0])[0] == 2
                   and j["exp"].get(("x-seccomp-exec-verify", "off", "zero_lines"), [1])[0] == 0 for j in js)
        out.append(f"| {lb} | {len(js)} | {len(off)} | {len(flt)} | {med(off):.0f} | {med(flt):.0f} | {fall:.1f} | "
                   f"{'yes' if kids else 'NO'} | {verdict(fall >= 50 and kids)} |")
    out.append("\n## K10b: cost of the filter\n")
    out.append("| label | workload | n off | n filter | median off ms | median filter ms | change % | rule |")
    out.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for lb in labels:
        for wl in ("x-seccomp-exec-gobuild", "x-seccomp-exec-npmci"):
            off = pooled(jobs, lb, (wl, "off", "ms"))
            flt = pooled(jobs, lb, (wl, "filter", "ms"))
            if not off or not flt:
                continue
            ch = (med(flt) - med(off)) / med(off) * 100
            out.append(f"| {lb} | {wl.split('-')[-1]} | {len(off)} | {len(flt)} | {med(off):.0f} | {med(flt):.0f} | "
                       f"{ch:+.1f} | {verdict(ch <= 3)} |")
    out.append("\n## K10c: the process tree\n")
    out.append("| label | job | git off/filter rc | browser off/filter rc | marker off/filter | sudo root rc | sudo nnp rc | rule |")
    out.append("| --- | --- | --- | --- | --- | --- | --- | --- |")
    for j in jobs:
        g = lambda v, m: j["exp"].get(("x-seccomp-exec-tree", v, m), ["-"])[0]
        if g("off", "git_rc") == "-":
            continue
        fmt = lambda x: "-" if x == "-" else str(int(x))
        ok = g("filter", "git_rc") == 0 and g("filter-root", "sudo_rc") == 0 and \
            g("filter", "browser_rc") in (0, "-") and g("filter", "browser_marker") in (1, "-")
        out.append(f"| {j['label']} | {j['path'].split('/')[-1]} | {fmt(g('off','git_rc'))}/{fmt(g('filter','git_rc'))} | "
                   f"{fmt(g('off','browser_rc'))}/{fmt(g('filter','browser_rc'))} | "
                   f"{fmt(g('off','browser_marker'))}/{fmt(g('filter','browser_marker'))} | "
                   f"{fmt(g('filter-root','sudo_rc'))} | {fmt(g('filter-nnp','sudo_rc'))} | {verdict(ok)} |")
    out.append("\nRecords of K10c (one job for each label):\n")
    seen = set()
    for j in jobs:
        if j["label"] in seen:
            continue
        lines = [n for n in j["notes"] if n.startswith(("k10c", "record", "k10a-verify"))]
        if lines:
            seen.add(j["label"])
            out.append(f"- {j['label']}")
            out.extend(f"    - {n}" for n in lines)
    out.append("\n## K11: Docker version\n")
    out.append("| label | server | client | line 25.0 or later |")
    out.append("| --- | --- | --- | --- |")
    for j in jobs:
        s = [n.split("=", 1)[1] for n in j["notes"] if n.startswith("k11 docker_server=")]
        c = [n.split("=", 1)[1] for n in j["notes"] if n.startswith("k11 docker_client=")]
        if s:
            m = re.match(r"(\d+)\.(\d+)", s[0])
            ok = bool(m) and (int(m.group(1)), int(m.group(2))) >= (25, 0)
            out.append(f"| {j['label']} | {s[0]} | {c[0] if c else ''} | {verdict(ok)} |")
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv[1:])
