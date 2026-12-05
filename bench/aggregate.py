# SPDX-License-Identifier: Apache-2.0
"""Aggregate the artifact folders of a campaign."""
import hashlib
import json
import os
import subprocess
from datetime import datetime, timezone

from bench import otlp, stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def artifact_folders(in_dir):
    """Return the artifact folders under in_dir, as paths relative to in_dir, sorted.

    An artifact folder is a folder that holds files. A folder that holds only folders
    is a group, for example the folder of one workflow run (in/<run id>/<artifact>/),
    and each folder in it is examined. An empty folder is an artifact folder with no
    files, so that the manifest shows it as skipped.
    """
    found = []

    def visit(rel):
        path = os.path.join(in_dir, rel) if rel else in_dir
        entries = sorted(os.listdir(path))
        dirs = [e for e in entries if os.path.isdir(os.path.join(path, e))]
        files = [e for e in entries if not os.path.isdir(os.path.join(path, e))]
        if rel and (files or not dirs):
            found.append(rel)
            return
        for name in dirs:
            visit(os.path.join(rel, name) if rel else name)

    visit("")
    return found


def _attr_plain(value):
    for key in ("stringValue", "intValue", "doubleValue", "boolValue"):
        if key in value:
            return value[key]
    if "kvlistValue" in value:
        return {kv["key"]: _attr_plain(kv.get("value", {})) for kv in value["kvlistValue"].get("values", [])}
    return None


def read_snapshot(path):
    """Return the body of the first pitcrew.telemetry.snapshot record, or None."""
    if not path or not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except ValueError:
                continue
            for rl in data.get("resourceLogs", []):
                for sl in rl.get("scopeLogs", []):
                    for rec in sl.get("logRecords", []):
                        if rec.get("eventName") == "pitcrew.telemetry.snapshot":
                            return _attr_plain(rec.get("body", {}))
    return None


def _bump(table, key):
    key = "unknown" if key in (None, "") else str(key)
    table[key] = table.get(key, 0) + 1


def runner_facts(snapshots, rates, image_versions):
    """Count the runner facts. Only the named fields are taken. No host name."""
    facts = {"snapshots": len(snapshots), "cpu_model": {}, "memory_mb": {}, "kernel": {}, "image_version": {}}
    for body in snapshots:
        _bump(facts["cpu_model"], (body.get("cpu") or {}).get("model"))
        _bump(facts["memory_mb"], (body.get("memory") or {}).get("total_mb"))
        _bump(facts["kernel"], (body.get("os") or {}).get("kernel_release"))
    for version in image_versions:
        _bump(facts["image_version"], version)
    if rates:
        facts["fsync_rate"] = {
            "min": round(min(rates), 3),
            "p50": round(stats.percentile(rates, 50), 3),
            "max": round(max(rates), 3),
            "values": len(rates),
        }
    else:
        facts["fsync_rate"] = None
    return facts


def _git_head():
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha
    try:
        return subprocess.run(
            ["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def read_collect_report(path):
    """Return the runs of the report of scripts/collect.sh, or [] when there is no report."""
    if not path:
        return []
    with open(path, encoding="utf-8") as handle:
        return json.load(handle).get("runs", [])


def aggregate(in_dir, campaign, out_dir, archive=None, collect_report=None):
    os.makedirs(out_dir, exist_ok=True)
    samples = []
    skipped = []
    snapshots = []
    rates = []
    image_versions = []
    run_ids = set()
    artifacts = 0
    for name in artifact_folders(in_dir):
        folder = os.path.join(in_dir, name)
        job_path = os.path.join(folder, "job.json")
        if not os.path.exists(job_path):
            skipped.append({"folder": name, "reason": "no job.json"})
            continue
        with open(job_path, encoding="utf-8") as handle:
            job = json.load(handle)
        if job.get("campaign") != campaign:
            skipped.append({"folder": name, "reason": "other campaign"})
            continue
        spans_path = os.path.join(os.path.dirname(job_path), "bench.otlp.jsonl")
        if not os.path.exists(spans_path):
            skipped.append({"folder": name, "reason": "no bench.otlp.jsonl"})
            continue
        artifacts += 1
        run_id = str(job.get("run_id", "local"))
        run_ids.add(run_id)
        job_id = "%s-%s-%s" % (job["window"], job["job_index"], run_id)
        for run in otlp.read_runs(spans_path):
            sample = {
                "campaign": job["campaign"],
                "window": job["window"],
                "suite": run.get("suite", job.get("suite")),
                "cell": run["cell"],
                "variant": run["variant"],
                "job_index": job["job_index"],
                "job_id": job_id,
                "block": run["block"],
                "half": run.get("half"),
                "position": run["position"],
                "warmup": run["warmup"],
                "status": run["status"],
                "exit_code": run["exit_code"],
                "duration_s": run["duration_s"],
                "nosync_calls": run.get("nosync_calls", 0),
                "fsync_rate": job.get("fsync_rate_start"),
                "runner_label": job.get("runner_label"),
                "pit_version": job.get("pit_version"),
            }
            # A cell can record numbers that are not times (metrics.txt), for example tps.
            metrics = {k[len("metric."):]: v for k, v in run.items() if k.startswith("metric.")}
            if metrics:
                sample["metrics"] = metrics
            samples.append(sample)
        for key in ("fsync_rate_start", "fsync_rate_end"):
            if job.get(key) is not None:
                rates.append(job[key])
        image_versions.append(job.get("image_version"))
        snap = read_snapshot(os.path.join(os.path.dirname(job_path), "pit.otlp.jsonl"))
        if snap:
            snapshots.append(snap)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    with open(os.path.join(out_dir, "samples.json"), "w", encoding="utf-8") as handle:
        json.dump({"campaign": campaign, "samples": samples}, handle, indent=1)
        handle.write("\n")
    with open(os.path.join(out_dir, "runners.json"), "w", encoding="utf-8") as handle:
        json.dump(runner_facts(snapshots, rates, image_versions), handle, indent=1)
        handle.write("\n")
    with open(os.path.join(ROOT, "bench.lock.json"), encoding="utf-8") as handle:
        lock = json.load(handle)
    manifest = {
        "campaign": campaign,
        "generated_at": stamp,
        "artifacts": artifacts,
        "samples": len(samples),
        "workflow_run_ids": sorted(run_ids),
        "bench_commit": _git_head(),
        "pit_version": lock["pit_version"],
        "runner_label": lock["runner_label"],
        "action_tag": lock["action_tag"],
        "action_ref": lock["action_ref"],
        "archive_sha256": None,
        "skipped": skipped,
        # The runs of the campaign: attempt, conclusion and superseded duplicates (collect.sh).
        "runs": read_collect_report(collect_report),
    }
    if archive:
        digest = hashlib.sha256()
        with open(archive, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                digest.update(chunk)
        manifest["archive_sha256"] = digest.hexdigest()
    with open(os.path.join(out_dir, "MANIFEST.json"), "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=1)
        handle.write("\n")
    return manifest
