# SPDX-License-Identifier: Apache-2.0
import json
import os
import tempfile
import unittest

from bench import aggregate, otlp, stepspan


class StepSpanTest(unittest.TestCase):
    def test_two_spans_and_one_job_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "bench-c-w1-t1-1")
            lock = {"pit_version": "0.1.2", "runner_label": "ubuntu-24.04"}
            stepspan.record(out, "c", 1, 1, "T", "t1-setup-go", "off", 1_000_000_000, 3_000_000_000, lock=lock)
            stepspan.record(out, "c", 1, 1, "T", "t1-setup-go", "miss", 4_000_000_000, 10_000_000_000, lock=lock)
            runs = otlp.read_runs(os.path.join(out, "bench.otlp.jsonl"))
            self.assertEqual([r["variant"] for r in runs], ["off", "miss"])
            self.assertEqual([r["position"] for r in runs], [1, 2])
            self.assertAlmostEqual(runs[1]["duration_s"], 6.0)
            with open(os.path.join(out, "job.json")) as handle:
                self.assertEqual(json.load(handle)["cell"], "t1-setup-go")

    def test_aggregate_reads_the_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            art = os.path.join(tmp, "art", "bench-c-w1-t1-1")
            stepspan.record(art, "c", 1, 1, "T", "t1-setup-go", "off", 0, 2_000_000_000)
            stepspan.record(art, "c", 1, 1, "T", "t1-setup-go", "miss", 0, 5_000_000_000)
            manifest = aggregate.aggregate(os.path.join(tmp, "art"), "c", os.path.join(tmp, "res"), None)
            self.assertEqual(manifest["samples"], 2)


if __name__ == "__main__":
    unittest.main()
