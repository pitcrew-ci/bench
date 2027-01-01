#!/usr/bin/env python3
"""Aggregate the X8 result files into Markdown tables.

Input: jobs.jsonl (one JSON object for each job of the run, from the GitHub API:
name, started_at, completed_at, conclusion) and the result files of the jobs (lines:
exp <id> <variant> <metric>=<value>, and notes). Each result file is one job and one
measurement. The note "id label=L db=D variant=V round=R ... attempt=A" names the job.

The job start (started_at of the API, 1 s resolution) is time 0. The epoch_* values of
the runner clock give:
  job_ms      job start to the end of the database test (the main metric)
  healthy_ms  job start to the first "healthy" event of the database container
  first_ms    job start to the start of the first step
Direct durations: install_ms, start_ms (step variants: docker run to healthy;
bg-garage and bg-pit: the wait step alone),
ready_ms (SELECT 1 wait before the test), work_ms (the database test alone).

Verdict of a comparison:
  SHIP   the variant median is lower, the IQRs do not overlap (variant Q3 < base Q1),
         and n >= 5 on each side
  NO     the variant median is equal or higher, or the variant has no sample
  MAYBE  all other cases (lower, but inside the spread, or n < 5)
A change inside the spread is not a SHIP. "Round wins" counts the rounds in which the
variant job was faster than the base job of the same round (information only).
Usage: aggregate.py jobs.jsonl <results.txt> [more files ...]
"""
import calendar
import json
import statistics
import sys
import time
from collections import defaultdict

VARIANTS = ["svc-default", "svc-tuned", "svc-garage", "step-garage", "step-seccomp", "bg-garage", "bg-pit"]
# (variant, base, metric, text)
COMPARE = [
    ("svc-tuned", "svc-default", "job_ms", "services, tuned health options"),
    ("svc-garage", "svc-default", "job_ms", "services, garage preset"),
    ("step-garage", "svc-default", "job_ms", "step start, garage preset and prepull"),
    ("step-seccomp", "svc-default", "job_ms", "step start with seccomp profile"),
    ("step-garage", "svc-garage", "job_ms", "step start against services, same preset"),
    ("step-seccomp", "step-garage", "job_ms", "seccomp profile against none, step start"),
    ("bg-garage", "svc-default", "job_ms", "background start, garage preset"),
    ("bg-garage", "svc-garage", "job_ms", "background start against services, same preset"),
    ("bg-garage", "step-garage", "job_ms", "background start against step start, same preset"),
    ("bg-pit", "svc-default", "job_ms", "pit garage start"),
    ("bg-pit", "svc-garage", "job_ms", "pit garage start against services, same preset"),
    ("bg-pit", "step-garage", "job_ms", "pit garage start against step start, same preset"),
    ("bg-garage", "step-garage", "install_ms", "background start, install step alone"),
    ("svc-tuned", "svc-default", "healthy_ms", "tuned health options, time to healthy"),
    ("svc-garage", "svc-default", "work_ms", "garage settings, database test alone"),
    ("step-seccomp", "step-garage", "work_ms", "seccomp profile, database test alone"),
]
PARTS = ["job_ms", "healthy_ms", "first_ms", "install_ms", "start_ms", "ready_ms", "work_ms"]


def epoch_ms(text):
    return calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%SZ")) * 1000


def load_jobs(path):
    jobs = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                j = json.loads(line)
                jobs[j["name"]] = j
    return jobs


def load_results(paths):
    best = {}
    for path in paths:
        r = {"m": {}, "fails": [], "id": None, "attempt": 1}
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                p = line.split()
                if len(p) == 4 and p[0] == "exp" and "=" in p[3]:
                    k, v = p[3].split("=", 1)
                    try:
                        r["m"][k] = float(v)
                    except ValueError:
                        pass
                elif p[:2] == ["note", "id"]:
                    kv = dict(w.split("=", 1) for w in p[2:] if "=" in w)
                    r["id"] = (kv["label"], kv["db"], kv["variant"], kv["round"])
                    r["attempt"] = int(kv.get("attempt", "1"))
                elif p[:2] == ["note", "fail"]:
                    r["fails"].append(line[5:].strip())
        if r["id"] and (r["id"] not in best or best[r["id"]]["attempt"] < r["attempt"]):
            best[r["id"]] = r
    return best


def derive(r, job):
    m = dict(r["m"])
    if job and job.get("started_at"):
        t0 = epoch_ms(job["started_at"])
        for out, src in (("job_ms", "epoch_end"), ("healthy_ms", "epoch_healthy"), ("first_ms", "epoch_first")):
            if src in m:
                m[out] = m[src] - t0
    return m


def q(vals):
    if len(vals) < 2:
        return vals[0], vals[0]
    a = statistics.quantiles(vals, n=4, method="inclusive")
    return a[0], a[2]


def sec(ms):
    return "%.1f s" % (ms / 1000)


def cell(vals):
    if not vals:
        return ""
    lo, hi = q(vals)
    return "%s (%s to %s)" % (sec(statistics.median(vals)), sec(lo), sec(hi))


def verdict(bv, vv):
    if not vv:
        return "NO (n = 0)"
    if statistics.median(vv) >= statistics.median(bv):
        return "NO"
    if min(len(bv), len(vv)) < 5:
        return "MAYBE (n < 5)"
    if q(vv)[1] < q(bv)[0]:
        return "SHIP"
    return "MAYBE"


def main(argv):
    jobs = load_jobs(argv[1])
    res = load_results(argv[2:])
    data = defaultdict(lambda: defaultdict(dict))  # (label, db) -> variant -> round -> metrics
    fails = []
    for (label, db, variant, rnd), r in sorted(res.items()):
        job = jobs.get("m %s %s %s %s" % (label, db, variant, rnd))
        fails += ["%s %s %s round %s: %s" % (label, db, variant, rnd, f) for f in r["fails"]]
        m = derive(r, job)
        if "epoch_end" not in m:
            continue
        data[(label, db)][variant][rnd] = m
    out = []
    for (label, db) in sorted(data):
        g = data[(label, db)]
        out += ["### %s, %s" % (db, label), ""]
        out += ["| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        best = None
        for v in VARIANTS:
            if v not in g:
                continue
            cols = [cell([m[k] for m in g[v].values() if k in m]) for k in PARTS]
            out.append("| %s | %d | %s |" % (v, len(g[v]), " | ".join(cols)))
            jm = statistics.median([m["job_ms"] for m in g[v].values() if "job_ms" in m] or [float("inf")])
            if best is None or jm < best[1]:
                best = (v, jm)
        out.append("")
        out += ["| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |",
                "| --- | --- | --- | --- | --- | --- | --- |"]
        for v, b, metric, text in COMPARE:
            if b not in g or v not in g:
                continue
            bv = [m[metric] for m in g[b].values() if metric in m]
            vv = [m[metric] for m in g.get(v, {}).values() if metric in m]
            if not bv:
                continue
            gain = ""
            if vv:
                gain = "%+.1f %%" % ((statistics.median(vv) - statistics.median(bv)) / statistics.median(bv) * 100)
            pairs = [(g[v][k][metric], g[b][k][metric]) for k in g.get(v, {})
                     if k in g[b] and metric in g[v][k] and metric in g[b][k]]
            wins = "%d of %d" % (sum(1 for a, c in pairs if a < c), len(pairs))
            out.append("| %s (%s) | %s | %s | %d, %d | %s | %s | %s |" % (
                text, metric, cell(bv), cell(vv) or "none", len(bv), len(vv), gain, wins, verdict(bv, vv)))
        out.append("")
        if best:
            out += ["Shortest median job time: %s (%s)." % (best[0], sec(best[1])), ""]
    if fails:
        out += ["Failed measurements:", ""] + ["- %s" % f for f in fails] + [""]
    missing = [n for n, j in jobs.items() if n.startswith("m ") and j.get("conclusion") != "success"]
    if missing:
        out += ["Jobs without success: %s" % ", ".join(sorted(missing)), ""]
    print("\n".join(out))


if __name__ == "__main__":
    main(sys.argv)
