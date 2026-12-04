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

    def test_prepare_gets_the_pit_binary(self):
        prepare = os.path.join(self.cell, "prepare.sh")
        with open(prepare, "w") as f:
            f.write('#!/bin/sh\nset -eu\nprintf "%s" "$BENCH_PIT" > "$BENCH_WORK/../prepare-pit"\n')
        os.chmod(prepare, 0o755)
        code, _ = self.run_cell()
        self.assertEqual(code, 0)
        found = [os.path.join(d, "prepare-pit") for d, _, files in os.walk(self.tmp.name) if "prepare-pit" in files]
        self.assertEqual(len(found), 1)
        with open(found[0]) as f:
            self.assertEqual(f.read(), self.pit)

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
        # Every nosync run fails, so the job fails. The failed runs stay in the data.
        self.assertEqual(code, 1)
        failed = [r for r in runs if r["status"] == "failed"]
        self.assertTrue(failed)
        self.assertTrue(all(r["exit_code"] == 3 and r["variant"] == "nosync" for r in failed))
        self.assertEqual(len(runs), 10)

    def test_job_fails_when_a_variant_has_no_ok_run(self):
        code, runs = self.run_cell({"BENCH_FAIL": "1"})
        self.assertEqual(code, 1)
        self.assertEqual(len(runs), 10)
        self.assertTrue(any(r["status"] == "ok" for r in runs))

    def test_allow_no_ok_keeps_the_job_green(self):
        import json

        path = os.path.join(self.cell, "cell.json")
        with open(path, encoding="utf-8") as handle:
            cell = json.load(handle)
        cell["allow_no_ok"] = ["nosync"]
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(cell, handle)
        code, runs = self.run_cell({"BENCH_FAIL": "1"})
        self.assertEqual(code, 0)
        self.assertTrue(any(r["status"] == "failed" for r in runs))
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


class SummaryTest(unittest.TestCase):
    def test_counts_and_empty_variants(self):
        outcomes = [
            ("off", "ok", True),
            ("off", "ok", False),
            ("off", "failed", False),
            ("pit", "failed", False),
            ("pit", "failed", False),
            ("crash", "expected_fail", False),
        ]
        lines, empty = runner.summarize_outcomes("c1", outcomes)
        self.assertIn("bench-summary c1 off: ok=1 failed=1 expected_fail=0", lines)
        self.assertIn("bench-summary c1 pit: ok=0 failed=2 expected_fail=0", lines)
        self.assertEqual(empty, ["pit"])
        _, empty = runner.summarize_outcomes("c1", outcomes, ["pit"])
        self.assertEqual(empty, [])


if __name__ == "__main__":
    unittest.main()


class HookOrderTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pit = make_pit(self.tmp.name, FAKE_PIT)
        self.cell = os.path.join(self.tmp.name, "cell")
        src = os.path.join(os.path.dirname(__file__), "fixtures", "cell-order")
        os.makedirs(self.cell)
        for name in os.listdir(src):
            shutil.copyfile(os.path.join(src, name), os.path.join(self.cell, name))
        self.out = os.path.join(self.tmp.name, "out")
        self.calls = []

    def fake_sudo(self, args, local):
        self.calls.append("sudo " + args[0])
        with open(os.path.join(self.out, "work", "order.log"), "a") as handle:
            handle.write("umount\n" if args[0] == "umount" else "")
        return True

    def test_stop_then_umount_then_down(self):
        data = os.path.join(self.out, "work", "data")

        def fake_mount(pit_bin, specs, work, base, local):
            if not specs:
                return []
            os.makedirs(data, exist_ok=True)
            return [data]

        with mock.patch.object(runner, "_mount_tmpfs", fake_mount), mock.patch.object(runner, "_sudo", self.fake_sudo):
            code = runner.run_cell(self.cell, self.out, "t", 1, 1, local=True, keep_runs=True, fsync_seconds=0.05, pit_bin=self.pit)
        self.assertEqual(code, 0)
        with open(os.path.join(self.out, "work", "order.log")) as handle:
            lines = handle.read().split()
        # off run, then tmpfs run (the order of the two is seeded)
        self.assertEqual(lines.count("umount"), 2)
        for i, word in enumerate(lines):
            if word == "umount":
                self.assertEqual(lines[i - 1], "stop")
                self.assertEqual(lines[i + 1], "down")

    def test_failed_umount_is_an_error_on_ci(self):
        def fake_mount(pit_bin, specs, work, base, local):
            return ["/nonexistent-mount"] if specs else []

        def failing(args, local):
            if args[0] == "umount":
                raise RuntimeError("sudo -n umount failed: target is busy")
            return True

        with mock.patch.object(runner, "_mount_tmpfs", fake_mount), mock.patch.object(runner, "_sudo", failing):
            code = runner.run_cell(self.cell, self.out, "t", 1, 1, local=False, keep_runs=True, fsync_seconds=0.05, pit_bin=self.pit)
        self.assertEqual(code, 1)
        runs = otlp.read_runs(os.path.join(self.out, "bench.otlp.jsonl"))
        self.assertTrue(any(r["status"] == "failed" for r in runs))


class HelperTest(unittest.TestCase):
    MOUNTINFO = (
        "20 1 8:1 / / rw - ext4 /dev/sda1 rw\n"
        "30 20 0:25 / /work/out/data rw - tmpfs tmpfs rw\n"
    )

    def test_fstype_and_tmpfs_below(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "mountinfo")
            with open(path, "w") as handle:
                handle.write(self.MOUNTINFO)
            self.assertEqual(runner.mount_fstype("/work/out/data/pg", path), "tmpfs")
            self.assertEqual(runner.mount_fstype("/work/other", path), "ext4")
            self.assertEqual(runner.tmpfs_mounts_below("/work/out", path), ["/work/out/data"])
            self.assertEqual(runner.tmpfs_mounts_below("/work/zzz", path), [])

    def test_timer_kills_and_short_run_has_no_polling_step(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = os.path.join(tmp, "s.sh")
            with open(script, "w") as handle:
                handle.write("#!/usr/bin/env bash\nsleep 30\n")
            code, timed_out = runner._run_hook(script, dict(os.environ), timeout=0.3)
            self.assertEqual((code, timed_out), (124, True))
            quick = os.path.join(tmp, "q.sh")
            with open(quick, "w") as handle:
                handle.write("#!/usr/bin/env bash\ntrue\n")
            import time

            t0 = time.monotonic()
            runner._run_hook(quick, dict(os.environ), timeout=5)
            self.assertLess(time.monotonic() - t0, 0.04)
