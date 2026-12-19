# SPDX-License-Identifier: Apache-2.0
"""Statistics of a campaign: paired differences and a cluster bootstrap."""
import json
import math
import random
import statistics
from datetime import datetime, timezone

SCHEMA = "pitcrew-bench-summary/1"
MIN_JOBS = 10
MAX_OFF_FAILED_SHARE = 0.10
MIN_SAVED_S = 1.0
MIN_SAVED_SHARE = 0.02


def percentile(values, p):
    """Return the p-th percentile (0 to 100) with linear interpolation."""
    if not values:
        raise ValueError("no values")
    data = sorted(values)
    if len(data) == 1:
        return float(data[0])
    rank = (len(data) - 1) * p / 100.0
    low = int(math.floor(rank))
    high = min(low + 1, len(data) - 1)
    frac = rank - low
    return data[low] + (data[high] - data[low]) * frac


def _counted(samples, cell, variant):
    return [
        s for s in samples if s["cell"] == cell and s["variant"] == variant and not s["warmup"]
    ]


def pairs(samples, cell, variant, base="off"):
    """Return the pairs of the baseline run and the variant run.

    The baseline is the off variant unless the cell names another one.

    One pair for each (job_id, block, half) where both runs have status ok
    and are no warm-up runs.
    """
    off = {}
    var = {}
    for s in samples:
        if s["cell"] != cell or s["warmup"] or s["status"] != "ok":
            continue
        key = (s["job_id"], s["block"], s["half"])
        if s["variant"] == base:
            off[key] = s
        elif s["variant"] == variant:
            var[key] = s
    result = []
    for key in sorted(off):
        if key in var:
            o = off[key]["duration_s"]
            v = var[key]["duration_s"]
            result.append(
                {
                    "job_id": key[0],
                    "block": key[1],
                    "half": key[2],
                    "off_s": o,
                    "variant_s": v,
                    "saved_s": o - v,
                    "ratio": (o / v) if v > 0 else float("nan"),
                }
            )
    return result


def cluster_bootstrap(items, stat, resamples=10000, seed=20261203):
    """Return the 2.5 % and 97.5 % points of the median of `stat`.

    The bootstrap resamples the job_id values with replacement and takes
    all items of each drawn job.
    """
    by_job = {}
    for item in items:
        by_job.setdefault(item["job_id"], []).append(item[stat])
    jobs = list(by_job.values())
    if not jobs:
        return (None, None)
    rng = random.Random(seed)
    n = len(jobs)
    medians = []
    for _ in range(resamples):
        drawn = []
        for _ in range(n):
            drawn.extend(jobs[rng.randrange(n)])
        medians.append(statistics.median(drawn))
    return (percentile(medians, 2.5), percentile(medians, 97.5))


def _round(x):
    return None if x is None else round(x, 6)


def _ci(low, high):
    return [_round(low), _round(high)]


def _run_block(samples, cell, variant, resamples, seed):
    runs = [s for s in _counted(samples, cell, variant) if s["status"] == "ok"]
    values = [s["duration_s"] for s in runs]
    if not values:
        return {"p50": None, "p95": None, "min": None, "max": None, "median_ci": [None, None], "runs": 0}
    items = [{"job_id": s["job_id"], "v": s["duration_s"]} for s in runs]
    low, high = cluster_bootstrap(items, "v", resamples, seed)
    return {
        "p50": _round(percentile(values, 50)),
        "p95": _round(percentile(values, 95)),
        "min": _round(min(values)),
        "max": _round(max(values)),
        "median_ci": _ci(low, high),
        "runs": len(values),
    }


def _ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(xs, ys):
    if len(xs) < 3:
        return None
    rx, ry = _ranks(xs), _ranks(ys)
    mx, my = statistics.fmean(rx), statistics.fmean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return None if den == 0 else num / den


def _fsync_block(samples, cell, prs):
    rate = {}
    for s in samples:
        if s["cell"] == cell and s.get("fsync_rate") is not None:
            rate[s["job_id"]] = s["fsync_rate"]
    per_job = {}
    for p in prs:
        per_job.setdefault(p["job_id"], []).append(p["ratio"])
    jobs = [j for j in per_job if j in rate]
    if len(jobs) < 3:
        return {"spearman": None, "thirds": []}
    xs = [rate[j] for j in jobs]
    ys = [statistics.median(per_job[j]) for j in jobs]
    order = sorted(range(len(jobs)), key=lambda i: xs[i])
    size = len(order) / 3.0
    thirds = []
    for t in range(3):
        idx = order[int(round(t * size)) : int(round((t + 1) * size))]
        if idx:
            thirds.append(
                {
                    "rate_p50": _round(statistics.median([xs[i] for i in idx])),
                    "ratio_median": _round(statistics.median([ys[i] for i in idx])),
                }
            )
    return {"spearman": _round(spearman(xs, ys)), "thirds": thirds}


def _billed_changed(samples, cell, variant, base="off"):
    """Share of jobs where the billed whole minutes differ between the baseline and variant."""
    totals = {}
    for s in _counted(samples, cell, base) + _counted(samples, cell, variant):
        if s["status"] != "ok":
            continue
        totals.setdefault(s["job_id"], {}).setdefault(s["variant"], []).append(s["duration_s"])
    changed = total = 0
    for per in totals.values():
        if base in per and variant in per:
            total += 1
            if math.ceil(sum(per[base]) / 60.0) != math.ceil(sum(per[variant]) / 60.0):
                changed += 1
    return _round(changed / total) if total else None


def verdict_of(saved_ci, saved_median, off_median):
    low, high = saved_ci
    if low is None or off_median is None:
        return "no clear difference"
    threshold = max(MIN_SAVED_S, MIN_SAVED_SHARE * off_median)
    if low > 0 and saved_median >= threshold:
        return "gain"
    if high < 0 and -saved_median >= threshold:
        return "slower"
    return "no clear difference"


def _metric_medians(samples, cell, variant):
    """Return the median of each metric of the counted ok runs, or None when the runs have no metric."""
    values = {}
    for s in _counted(samples, cell, variant):
        if s["status"] != "ok":
            continue
        for name, value in (s.get("metrics") or {}).items():
            values.setdefault(name, []).append(value)
    if not values:
        return None
    return {name: _round(statistics.median(v)) for name, v in sorted(values.items())}


def summarize(samples, campaign, kinds=None, resamples=10000, seed=20261203, now=None, baselines=None):
    """Summarize each cell and variant. The runs of two runner labels are never mixed.

    Each entry names its runner label. A cell that runs on more than one
    label (suite M) has one entry for each label.

    `baselines` maps a cell to a dict of variant to baseline variant. A
    variant with no entry is compared with off.
    """
    kinds = kinds or {}
    baselines = baselines or {}
    cells = []
    groups = []
    for s in samples:
        key = (s["cell"], s.get("runner_label"))
        if key not in groups:
            groups.append(key)
    for cell, label in groups:
        part = [s for s in samples if s["cell"] == cell and s.get("runner_label") == label]
        for entry in _cell_entries(part, cell, kinds, resamples, seed, baselines.get(cell) or {}):
            entry["runner_label"] = label
            cells.append(entry)
    stamp = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"schema": SCHEMA, "campaign": campaign, "generated_at": stamp, "cells": cells}


def _cell_entries(samples, cell, kinds, resamples, seed, baselines=None):
    """Return the summary entries of one cell. All samples have one runner label."""
    cells = []
    variants = []
    for s in samples:
        if s["cell"] == cell and s["variant"] not in variants:
            variants.append(s["variant"])
    if kinds.get(cell) == "check":
        for variant in variants:
            counts = {}
            for s in _counted(samples, cell, variant):
                counts[s["status"]] = counts.get(s["status"], 0) + 1
            cells.append(
                {"cell": cell, "variant": variant, "kind": "check", "status_counts": counts}
            )
        return cells
    suite = next(s["suite"] for s in samples if s["cell"] == cell)
    baselines = baselines or {}
    for variant in variants:
        if variant == "off":
            continue
        base = baselines.get(variant, "off")
        off_all = _counted(samples, cell, base)
        off_failed = sum(1 for s in off_all if s["status"] == "failed")
        off_share = off_failed / len(off_all) if off_all else 0.0
        prs = pairs(samples, cell, variant, base)
        jobs = sorted({p["job_id"] for p in prs})
        all_jobs = {s["job_id"] for s in samples if s["cell"] == cell}
        off_block = _run_block(samples, cell, base, resamples, seed)
        on_block = _run_block(samples, cell, variant, resamples, seed)
        if prs:
            s_med = statistics.median([p["saved_s"] for p in prs])
            s_lo, s_hi = cluster_bootstrap(prs, "saved_s", resamples, seed)
            r_med = statistics.median([p["ratio"] for p in prs])
            r_lo, r_hi = cluster_bootstrap(prs, "ratio", resamples, seed)
        else:
            s_med = r_med = None
            s_lo = s_hi = r_lo = r_hi = None
        if off_share > MAX_OFF_FAILED_SHARE or len(jobs) < MIN_JOBS or not prs:
            verdict = "unstable"
        else:
            verdict = verdict_of((s_lo, s_hi), s_med, off_block["p50"])
        entry = {
            "cell": cell,
            "variant": variant,
            "jobs": len(jobs),
            "pairs": len(prs),
            "runs": on_block["runs"],
            "failed_runs": sum(1 for s in _counted(samples, cell, variant) if s["status"] == "failed"),
            "off_failed_runs": off_failed,
            "jobs_in_data": len(all_jobs),
            "off": off_block,
            "on": on_block,
            "saved_s": {"median": _round(s_med), "ci": _ci(s_lo, s_hi)},
            "ratio": {"median": _round(r_med), "ci": _ci(r_lo, r_hi)},
            "verdict": verdict,
            "fsync_rate": _fsync_block(samples, cell, prs),
            "billed_minutes_changed": _billed_changed(samples, cell, variant, base) if suite == "R" else None,
        }
        if base != "off":
            entry["baseline"] = base
        off_metrics = _metric_medians(samples, cell, base)
        on_metrics = _metric_medians(samples, cell, variant)
        if off_metrics or on_metrics:
            entry["metrics"] = {"off": off_metrics, "on": on_metrics}
        cells.append(entry)
    return cells


def write_summary(samples_path, out_path, kinds=None, resamples=10000, seed=20261203, baselines=None):
    with open(samples_path, encoding="utf-8") as handle:
        data = json.load(handle)
    samples = data["samples"] if isinstance(data, dict) else data
    campaign = data.get("campaign") if isinstance(data, dict) else None
    if campaign is None and samples:
        campaign = samples[0]["campaign"]
    summary = summarize(samples, campaign, kinds, resamples, seed, baselines=baselines)
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=1)
        handle.write("\n")
    return summary
