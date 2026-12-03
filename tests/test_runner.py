# SPDX-License-Identifier: Apache-2.0
import os
import shutil
import tempfile
import unittest
from unittest import mock

from bench import otlp, runner
from tests.test_pitenv import FAKE_PIT, make_pit

FIXTURE = os.path.join(os.path.dirname(__file__), "fixtures", "cell-echo")


class RunnerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pit = make_pit(self.tmp.name, FAKE_PIT)
        self.cell = os.path.join(self.tmp.name, "cell")
        os.makedirs(self.cell)
        for name in os.listdir(FIXTURE):
            shutil.copyfile(os.path.join(FIXTURE, name), os.path.join(self.cell, name))
        self.out = os.path.join(self.tmp.name, "out")

    def run_cell(self, env=None):
        with mock.patch.dict(os.environ, env or {}):
            code = runner.run_cell(
                self.cell, self.out, "t", 1, 1, local=True, keep_runs=True,
                fsync_seconds=0.05, pit_bin=self.pit,
            )
        return code, otlp.read_runs(os.path.join(self.out, "bench.otlp.jsonl"))

    def test_run_count(self):
        code, runs = self.run_cell()
        self.assertEqual(code, 0)
        # warm-up (2 variants) + 2 blocks x 2 halves x 2 variants
        self.assertEqual(len(runs), 2 + 2 * 2 * 2)
        self.assertEqual(sum(1 for r in runs if r["warmup"]), 2)

    def test_off_runs_have_empty_preload(self):
        code, runs = self.run_cell()
        self.assertEqual(code, 0)
        found = 0
        for name in sorted(os.listdir(os.path.join(self.out, "work", "runs"))):
            with open(os.path.join(self.out, "work", "runs", name, "env.txt")) as handle:
                text = handle.read()
            if name.endswith("-off"):
                self.assertEqual(text, "")
                found += 1
            else:
                self.assertEqual(text, "/lib/fake-nosync.so")
        self.assertEqual(found, 5)

    def test_failed_run_stays_and_next_runs_go_on(self):
        code, runs = self.run_cell({"BENCH_FAIL": "1"})
        self.assertEqual(code, 0)
        failed = [r for r in runs if r["status"] == "failed"]
        self.assertTrue(failed)
        self.assertTrue(all(r["exit_code"] == 3 and r["variant"] == "nosync" for r in failed))
        self.assertEqual(len(runs), 10)
        self.assertTrue(any(r["status"] == "ok" for r in runs))

    def test_record_in_off_run_is_an_error(self):
        code, runs = self.run_cell({"BENCH_LEAK": "1"})
        self.assertEqual(code, 1)

    def test_job_json_has_rates(self):
        self.run_cell()
        import json

        with open(os.path.join(self.out, "job.json")) as handle:
            job = json.load(handle)
        self.assertGreater(job["fsync_rate_start"], 0)
        self.assertEqual(job["cell"], "cell-echo")


class CountTest(unittest.TestCase):
    def test_count_nosync_calls(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "nosync"))
            with open(os.path.join(d, "nosync", "1.rec"), "w") as h:
                h.write("nosync-record 1\npid 5\nmode skip\ncomm x\n")
                h.write("fsync 00000000000000000005 00000000000000000100\n")
                h.write("sync 00000000000000000002 00000000000000000000\n")
            self.assertEqual(runner.count_nosync_calls(d), 7)


if __name__ == "__main__":
    unittest.main()
