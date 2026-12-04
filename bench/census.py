# SPDX-License-Identifier: Apache-2.0
"""Write the census record of one job: the job ID, the label and the raw fsync rate."""
import json
import os
from datetime import datetime, timezone

from bench import fsyncrate

SCHEMA = "pitcrew.census/v1"
FSYNC_SECONDS = 5


def write(out_dir, run_id, job_index, label, pit_version, run_attempt="1", seconds=FSYNC_SECONDS, now=None):
    """Measure the fsync rate and write census.json into out_dir. Return the record."""
    os.makedirs(out_dir, exist_ok=True)
    rate = fsyncrate.measure(os.path.join(out_dir, "fsync"), seconds)
    stamp = now or datetime.now(timezone.utc)
    record = {
        "schema": SCHEMA,
        "job_id": "%s-%s" % (run_id, job_index),
        "run_id": str(run_id),
        "run_attempt": str(run_attempt),
        "job_index": int(job_index),
        "runner_label": label,
        "pit_version": pit_version,
        "image_version": os.environ.get("ImageVersion", "unknown"),
        "date": stamp.strftime("%Y-%m-%d"),
        "fsync_method": "fsync-4k-%ds/v1" % seconds,
        "fsync_rate": rate,
    }
    with open(os.path.join(out_dir, "census.json"), "w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=1)
        handle.write("\n")
    return record
