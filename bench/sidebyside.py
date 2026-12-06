# SPDX-License-Identifier: Apache-2.0
"""Suite P: collector and statistics of the side-by-side runs.

One run of side-by-side.yml has one pair of jobs for each project: the
standard job and the pit job. Both jobs run on the same commit in the same
workflow run. The collector reads the runs and the jobs from the GitHub API.
"""
import json
import os
import re
import statistics
import subprocess
from datetime import datetime, timezone

from bench import stats

SCHEMA = "pitcrew-bench-side-by-side/1"
TITLE = re.compile(r"^side-by-side (?P<campaign>\S+) r(?P<round>\d+)$")
JOB_NAME = re.compile(r"^(?P<project>[a-z0-9-]+) / (?P<side>[a-z0-9-]+)$")
ANNOTATION = re.compile(r"^cpu=(?P<cpu>.*); image=(?P<image>.*)$")
BASE_SIDE = "standard"


def run_gh(path, key):
    """Return the list of objects that `gh api --paginate` prints for path."""
    expr = ".%s[]" % key if key else ".[]"
    out = subprocess.run(
        ["gh", "api", "--paginate", path, "--jq", expr],
        check=True, capture_output=True, text=True,
    ).stdout
    return [json.loads(line) for line in out.splitlines() if line.strip()]


def _time(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def select_runs(runs, campaign):
    """Return (selected, skipped). Only the exact title of the campaign counts."""
    selected = []
    skipped = []
    for run in runs:
        m = TITLE.match(run.get("display_title") or "")
        if not m or m.group("campaign") != campaign:
            continue
        if run.get("status") == "completed":
            selected.append(run)
        else:
            skipped.append(
                {"run_id": str(run["id"]), "round": int(m.group("round")), "reason": "not completed"}
            )
    selected.sort(key=lambda r: int(TITLE.match(r["display_title"]).group("round")))
    skipped.sort(key=lambda s: s["round"])
    return selected, skipped


def parse_annotation(message):
    m = ANNOTATION.match(message or "")
    if not m:
        return {}
    return {"cpu": m.group("cpu").strip(), "image": m.group("image").strip()}


def parse_jobs(jobs, run, annotations):
    """Return (rows, skipped) of the jobs of one run."""
    rows = []
    skipped = []
    rnd = int(TITLE.match(run["display_title"]).group("round"))
    for job in jobs:
        m = JOB_NAME.match(job.get("name") or "")
        if not m or job.get("conclusion") == "skipped":
            continue
        if not job.get("completed_at") or not job.get("started_at"):
            skipped.append({"run_id": str(run["id"]), "reason": "job not completed"})
            continue
        created = _time(job["created_at"])
        started = _time(job["started_at"])
        completed = _time(job["completed_at"])
        steps = []
        for step in job.get("steps") or []:
            if step.get("started_at") and step.get("completed_at"):
                seconds = (_time(step["completed_at"]) - _time(step["started_at"])).total_seconds()
                steps.append({"name": step["name"], "conclusion": step.get("conclusion"), "seconds": seconds})
        note = annotations.get(job["id"], {})
        rows.append(
            {
                "run_id": str(run["id"]),
                "run_attempt": job.get("run_attempt", run.get("run_attempt", 1)),
                "round": rnd,
                "job_id": job["id"],
                "project": m.group("project"),
                "side": m.group("side"),
                "conclusion": job.get("conclusion"),
                "created_at": job["created_at"],
                "started_at": job["started_at"],
                "completed_at": job["completed_at"],
                "wall_s": (completed - started).total_seconds(),
                "queue_s": (started - created).total_seconds(),
                "steps": steps,
                "cpu": note.get("cpu", ""),
                "image": note.get("image", ""),
            }
        )
    return rows, skipped


def pair_rows(rows):
    """Pair the standard row and the treated row of each run, for each project.

    A pair needs two rows with the conclusion success and the same run attempt.
    A row of a pair where both cpu texts are known and differ has cpu_same false.
    """
    projects = {}
    for row in rows:
        entry = projects.setdefault(
            row["project"],
            {"treated": None, "pairs": [], "failed": {"standard": 0, "treated": 0}, "skipped": []},
        )
        if row["side"] != BASE_SIDE and entry["treated"] is None:
            entry["treated"] = row["side"]
    by_run = {}
    for row in rows:
        by_run.setdefault((row["project"], row["run_id"]), {})[row["side"]] = row
    for (project, run_id), sides in by_run.items():
        entry = projects[project]
        std = sides.get(BASE_SIDE)
        tr = sides.get(entry["treated"]) if entry["treated"] else None
        for key, r in (("standard", std), ("treated", tr)):
            if r is not None and r["conclusion"] != "success":
                entry["failed"][key] += 1
        if std is None or tr is None:
            entry["skipped"].append({"run_id": run_id, "reason": "job missing"})
            continue
        if std["conclusion"] != "success" or tr["conclusion"] != "success":
            continue
        if std["run_attempt"] != tr["run_attempt"]:
            entry["skipped"].append({"run_id": run_id, "reason": "attempts differ"})
            continue
        entry["pairs"].append(
            {
                "run_id": run_id,
                "standard_s": std["wall_s"],
                "treated_s": tr["wall_s"],
                "saved_s": std["wall_s"] - tr["wall_s"],
                "cpu_same": not (std["cpu"] and tr["cpu"] and std["cpu"] != tr["cpu"]),
            }
        )
    return projects


def _r(x):
    """Round to 3 digits and turn -0.0 into 0.0."""
    return None if x is None else round(x, 3) + 0.0


def _med(values):
    return _r(statistics.median(values)) if values else None


def _p95(values):
    return _r(stats.percentile(values, 95)) if values else None


def _step_medians(rows):
    seconds = {}
    for row in rows:
        for step in row["steps"]:
            seconds.setdefault(step["name"], []).append(step["seconds"])
    return {name: _r(statistics.median(v)) for name, v in seconds.items()}


def _project_entry(project, data, rows, resamples, seed):
    pairs = data["pairs"]
    std_s = [p["standard_s"] for p in pairs]
    tr_s = [p["treated_s"] for p in pairs]
    run_ids = [p["run_id"] for p in pairs]
    mine = [r for r in rows if r["project"] == project]
    rounds = len({r["run_id"] for r in mine}) or 1
    failed = data["failed"]
    std_med = statistics.median(std_s) if std_s else None
    if pairs:
        saved = [p["saved_s"] for p in pairs]
        saved_med = statistics.median(saved)
        items = [{"job_id": p["run_id"], "saved_s": p["saved_s"]} for p in pairs]
        low, high = stats.cluster_bootstrap(items, "saved_s", resamples, seed)
        ci = [_r(-high), _r(-low)]
    else:
        saved_med = low = high = None
        ci = [None, None]
    if len(pairs) < stats.MIN_JOBS or (failed["standard"] + failed["treated"]) / (2.0 * rounds) > stats.MAX_OFF_FAILED_SHARE:
        verdict = "unstable"
    else:
        verdict = stats.verdict_of((low, high), saved_med, std_med)
    delta = None if saved_med is None else -saved_med
    paired = set(run_ids)
    std_rows = [r for r in mine if r["side"] == BASE_SIDE and r["conclusion"] == "success"]
    tr_rows = [r for r in mine if r["side"] == data["treated"] and r["conclusion"] == "success"]
    return {
        "project": project,
        "treated_side": data["treated"],
        "n": len(pairs),
        "standard": {"median_s": _med(std_s), "p95_s": _p95(std_s)},
        "treated": {"median_s": _med(tr_s), "p95_s": _p95(tr_s)},
        "delta": {
            "median_s": _r(delta),
            "ci": ci,
            "share": _r(delta / std_med) if delta is not None and std_med else None,
        },
        "verdict": verdict,
        "failed": dict(failed),
        "cpu_mismatch": sum(1 for p in pairs if not p["cpu_same"]),
        "queue": {
            "standard_median_s": _med([r["queue_s"] for r in std_rows if r["run_id"] in paired]),
            "treated_median_s": _med([r["queue_s"] for r in tr_rows if r["run_id"] in paired]),
        },
        "steps": {"standard": _step_medians(std_rows), "treated": _step_medians(tr_rows)},
        "run_ids": run_ids,
    }


def summarize(rows, campaign, lock, runs, skipped, now=None, resamples=10000, seed=20261203):
    """Return the side-by-side.json document.

    The entry of a project has the key treated_side (the name of the side,
    for example pit) and the key treated (the numbers of that side).
    """
    paired = pair_rows(rows)
    skipped = list(skipped)
    projects = []
    for project, data in paired.items():
        for item in data["skipped"]:
            skipped.append({"run_id": item["run_id"], "reason": "%s: %s" % (project, item["reason"])})
        projects.append(_project_entry(project, data, rows, resamples, seed))
    stamp = now or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "schema": SCHEMA,
        "campaign": campaign,
        "generated_at": stamp,
        "runner_label": lock["runner_label"],
        "pit_version": lock["pit_version"],
        "action_tag": lock["action_tag"],
        "runs": [
            {
                "run_id": str(r["id"]),
                "round": int(TITLE.match(r["display_title"]).group("round")),
                "attempt": r.get("run_attempt", 1),
                "title": r["display_title"],
                "conclusion": r.get("conclusion"),
            }
            for r in runs
        ],
        "skipped": [{"run_id": s["run_id"], "reason": s["reason"]} for s in skipped],
        "projects": projects,
    }


def collect(campaign, out_dir, gh=run_gh, repo="pitcrew-ci/bench", workflow="side-by-side.yml", lock=None):
    """Read the runs of the campaign and write the two result files.

    Return the summary, or None (and write nothing) when no run matches.
    """
    if lock is None:
        from bench import runner

        lock = runner.load_lock()
    try:
        runs = gh("repos/%s/actions/workflows/%s/runs?per_page=100" % (repo, workflow), "workflow_runs")
    except subprocess.CalledProcessError as error:
        # A repository without the workflow file has no run of suite P.
        if "404" not in (error.stderr or ""):
            raise
        runs = []
    selected, skipped = select_runs(runs, campaign)
    if not selected:
        return None
    rows = []
    for run in selected:
        jobs = gh("repos/%s/actions/runs/%s/jobs?filter=latest&per_page=100" % (repo, run["id"]), "jobs")
        notes = {}
        for job in jobs:
            if JOB_NAME.match(job.get("name") or "") and job.get("completed_at"):
                try:
                    found = gh("repos/%s/check-runs/%s/annotations" % (repo, job["id"]), None)
                except subprocess.CalledProcessError:
                    found = []
                for item in found:
                    if item.get("title") == "runner":
                        notes[job["id"]] = parse_annotation(item.get("message"))
                        break
        got, bad = parse_jobs(jobs, run, notes)
        rows += got
        skipped += bad
    summary = summarize(rows, campaign, lock, selected, skipped)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "side-by-side.json"), "w", encoding="utf-8") as handle:
        json.dump(summary, handle, indent=1)
        handle.write("\n")
    with open(os.path.join(out_dir, "side-by-side-jobs.json"), "w", encoding="utf-8") as handle:
        json.dump(rows, handle, indent=1)
        handle.write("\n")
    return summary


NOT_MEASURED = "Not measured"


def _num(x, digits=2):
    return "-" if x is None else ("%." + str(digits) + "f") % x


def render_table(summary, projects):
    """Return the markdown of the table of suite P.

    summary is the content of side-by-side.json, or None. projects is the
    list of pairs/projects.json. A project with no data says Not measured.
    """
    if summary:
        out = [
            "Label: measured on GitHub-hosted runners (campaign %s, %s, pit %s, runner %s)."
            % (summary["campaign"], (summary.get("generated_at") or "")[:10], summary["pit_version"], summary["runner_label"]),
            "",
        ]
        data = {p["project"]: p for p in summary["projects"]}
    else:
        out = ["Not measured.", ""]
        data = {}
    out += [
        "| Project | Repository | Standard median (s) | pit median (s) | Change (s) [95 % CI] | Change (%) | Verdict | n | Run ids |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for project in projects:
        e = data.get(project["id"])
        if e is None:
            cells = [NOT_MEASURED] * 7
        elif e["n"] == 0:
            cells = [NOT_MEASURED] * 4 + [e["verdict"], "0", "-"]
        else:
            d = e["delta"]
            share = "-" if d["share"] is None else "%.1f %%" % (d["share"] * 100)
            cells = [
                _num(e["standard"]["median_s"]),
                _num(e["treated"]["median_s"]),
                "%s [%s, %s]" % (_num(d["median_s"]), _num(d["ci"][0]), _num(d["ci"][1])),
                share,
                e["verdict"],
                str(e["n"]),
                ", ".join(e["run_ids"]),
            ]
        out.append("| %s | %s | %s |" % (project["id"], project["repo"], " | ".join(cells)))
    return "\n".join(out) + "\n"
