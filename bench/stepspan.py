# SPDX-License-Identifier: Apache-2.0
"""Record the wall time of a workflow step as one run span.

Suite T measures steps that the harness cannot run, for example
`actions/setup-go`. A step before the measured step saves the time.
A step after it calls `bench step-span`. The files have the same form as
the files of `bench run`, so that `bench aggregate` reads them.
"""
import json
import os
import time

from bench import otlp

VERSION = "0.1.0"


def record(out_dir, campaign, window, job_index, suite, cell, variant, start_ns, end_ns=None, status="ok", lock=None):
    """Append one span and write job.json when it does not exist. Return the span position."""
    end_ns = end_ns or time.time_ns()
    os.makedirs(out_dir, exist_ok=True)
    spans = os.path.join(out_dir, "bench.otlp.jsonl")
    position = 1
    if os.path.exists(spans):
        position = len(otlp.read_runs(spans)) + 1
    lock = lock or {}
    resource = {
        "service.name": "pitcrew-bench",
        "service.version": VERSION,
        "pitcrew.bench.pit_version": lock.get("pit_version", "unknown"),
        "pitcrew.bench.runner_label": lock.get("runner_label", "unknown"),
    }
    attributes = {
        "pitcrew.bench.campaign": campaign,
        "pitcrew.bench.window": int(window),
        "pitcrew.bench.suite": suite,
        "pitcrew.bench.cell": cell,
        "pitcrew.bench.variant": variant,
        "pitcrew.bench.job_index": int(job_index),
        "pitcrew.bench.block": 1,
        "pitcrew.bench.half": 1,
        "pitcrew.bench.position": position,
        "pitcrew.bench.warmup": False,
        "pitcrew.bench.status": status,
        "pitcrew.bench.exit_code": 0 if status == "ok" else 1,
        "pitcrew.bench.nosync_calls": 0,
        "pitcrew.bench.data_fstype": "none",
    }
    otlp.write_run(spans, resource, {"start_ns": start_ns, "end_ns": end_ns, "attributes": attributes, "ok": status == "ok"})
    job_path = os.path.join(out_dir, "job.json")
    if not os.path.exists(job_path):
        job = {
            "campaign": campaign,
            "window": int(window),
            "suite": suite,
            "cell": cell,
            "job_index": int(job_index),
            "seed": "step|%s|%s|%s" % (campaign, cell, job_index),
            "order": [],
            "runner_label": lock.get("runner_label", "unknown"),
            "pit_version": lock.get("pit_version", "unknown"),
            "image_version": os.environ.get("ImageVersion", "local"),
            "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
            "fsync_rate_start": None,
            "fsync_rate_end": None,
        }
        with open(job_path, "w", encoding="utf-8") as handle:
            json.dump(job, handle, indent=1)
            handle.write("\n")
    return position
