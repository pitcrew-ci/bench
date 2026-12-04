# SPDX-License-Identifier: Apache-2.0
"""Tests of the macOS path of the harness (suite M) and of the runner label split."""
import json
import os
import random
import shutil
import tempfile
import unittest
from unittest import mock

from bench import aggregate, check, otlp, pitenv, render, runner, stats
from tests.test_pitenv import make_pit
from tests.test_stats import make_samples

FAKE_PIT_MACOS = """#!/bin/sh
if [ "$2" = "--revert" ]; then
  echo revert >> "$(dirname "$PIT_DIR")/revert.log"
  exit 0
fi
{
echo "PIT_NOSYNC_LIB=/lib/fake-nosync.dylib"
echo "NOSYNC_MODE=skip"
echo "NOSYNC_DIR=/tmp/fake-dir"
} >> "$GITHUB_ENV"
"""

FAKE_PIT_LINUX_ON_MACOS = """#!/bin/sh
echo "LD_PRELOAD=/lib/fake-nosync.so" >> "$GITHUB_ENV"
"""

MOUNT_OUTPUT = """\
/dev/disk3s1s1 on / (apfs, sealed, local, read-only, journaled)
devfs on /dev (devfs, local, nobrowse)
/dev/disk3s5 on /System/Volumes/Data (apfs, local, journaled, nobrowse, protect)
/dev/disk4 on /Users/runner/work/_temp/out/work/data (hfs, local, nodev, nosuid, noatime, nobrowse)
/dev/disk5 on /Volumes/My Disk (apfs, local, nodev, nosuid, journaled)
"""

CELL_JSON = {
    "id": "cell-mac", "suite": "M", "kind": "timed",
    "blocks": 1, "warmup": False, "timeout_s": 30,
    "variants": [{"id": "off"}, {"id": "nosync", "nosync": "skip"}],
}

RUN_SH = """#!/usr/bin/env bash
set -euo pipefail
printf '%s|%s|%s|%s' "${PIT_NOSYNC_LIB:-}" "${LD_PRELOAD:-}" "${DYLD_INSERT_LIBRARIES:-}" "${BENCH_PIT:-}" > "$BENCH_RUN_DIR/env.txt"
echo "tps 123.5" > "$BENCH_RUN_DIR/metrics.txt"
"""


def macos(value=True):
    return mock.patch.object(pitenv, "is_macos", lambda system=None: value)


class PitEnvMacosTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_capture_takes_pit_nosync_lib(self):
        pit = make_pit(self.tmp.name, FAKE_PIT_MACOS)
        got = pitenv.capture(pit, os.path.join(self.tmp.name, "work"), system="Darwin")
        self.assertEqual(
            got,
            {"PIT_NOSYNC_LIB": "/lib/fake-nosync.dylib", "NOSYNC_MODE": "skip", "NOSYNC_DIR": "/tmp/fake-dir"},
        )

    def test_capture_fails_without_pit_nosync_lib(self):
        pit = make_pit(self.tmp.name, FAKE_PIT_LINUX_ON_MACOS)
        with self.assertRaises(pitenv.PitEnvError):
            pitenv.capture(pit, os.path.join(self.tmp.name, "work"), system="Darwin")

    def test_nosync_variant_gets_the_library_path_and_no_dyld(self):
        captured = {"PIT_NOSYNC_LIB": "/lib/x.dylib", "NOSYNC_MODE": "skip", "NOSYNC_DIR": "/d"}
        env = pitenv.run_env({"PATH": "/bin"}, {"id": "nosync", "nosync": "skip"}, captured, "/run", system="Darwin")
        self.assertEqual(env["PIT_NOSYNC_LIB"], "/lib/x.dylib")
        self.assertEqual(env["NOSYNC_MODE"], "skip")
        self.assertEqual(env["NOSYNC_DIR"], "/run/nosync")
        self.assertNotIn("LD_PRELOAD", env)
        self.assertNotIn("DYLD_INSERT_LIBRARIES", env)

    def test_off_variant_has_no_macos_key(self):
        captured = {"PIT_NOSYNC_LIB": "/lib/x.dylib"}
        base = {
            "PIT_NOSYNC_LIB": "/lib/x.dylib", "DYLD_INSERT_LIBRARIES": "/lib/x.dylib",
            "NOSYNC_INHERIT": "1", "NOSYNC_MODE": "skip", "PATH": "/bin",
        }
        variant = {"id": "off", "env": {"PIT_NOSYNC_LIB": "/lib/y.dylib", "A": "1"}}
        env = pitenv.run_env(base, variant, captured, "/run", system="Darwin")
        self.assertEqual(env, {"PATH": "/bin", "A": "1"})

    def test_linux_keeps_its_three_keys(self):
        base = {"PIT_NOSYNC_LIB": "/lib/x.so", "LD_PRELOAD": "/lib/x.so"}
        env = pitenv.run_env(base, {"id": "off"}, {}, "/run", system="Linux")
        self.assertEqual(env, {"PIT_NOSYNC_LIB": "/lib/x.so"})


class MountTest(unittest.TestCase):
    def test_parse_mount_output(self):
        mounts = runner.parse_mac_mounts(MOUNT_OUTPUT)
        self.assertIn(("/", "apfs"), mounts)
        self.assertIn(("/Volumes/My Disk", "apfs"), mounts)
        self.assertIn(("/Users/runner/work/_temp/out/work/data", "hfs"), mounts)

    def test_fstype_and_mounts_below(self):
        mounts = runner.parse_mac_mounts(MOUNT_OUTPUT)
        self.assertEqual(runner.mac_mount_fstype("/Users/runner/work/_temp/out/work/data/fio", mounts), "hfs")
        self.assertEqual(runner.mac_mount_fstype("/Users/runner/work/_temp/out/work/other", mounts), "apfs")
        self.assertEqual(
            runner.mac_mounts_below("/Users/runner/work/_temp/out/work", mounts),
            ["/Users/runner/work/_temp/out/work/data"],
        )
        self.assertEqual(runner.mac_mounts_below("/Users/runner/work/_temp/zzz", mounts), [])

    def test_ram_fstype(self):
        with macos(True):
            self.assertEqual(runner.ram_fstype(), "hfs")
        with macos(False):
            self.assertEqual(runner.ram_fstype(), "tmpfs")


class MetricsTest(unittest.TestCase):
    def test_read_metrics(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "metrics.txt"), "w") as h:
                h.write("tps 410.25\nBad 1\nlatency_ms x\nextra 1 2\n")
            self.assertEqual(runner.read_metrics(d), {"pitcrew.bench.metric.tps": 410.25})
            os.unlink(os.path.join(d, "metrics.txt"))
            self.assertEqual(runner.read_metrics(d), {})


class UnmountMacosTest(unittest.TestCase):
    def test_revert_removes_the_ram_disks(self):
        with tempfile.TemporaryDirectory() as tmp:
            pit = make_pit(tmp, FAKE_PIT_MACOS)
            work = os.path.join(tmp, "work")
            os.makedirs(work)
            with macos(True):
                errors = runner._unmount(pit, [os.path.join(work, "data")], work, local=False)
            self.assertEqual(errors, [])
            with open(os.path.join(work, "revert.log")) as handle:
                self.assertEqual(handle.read(), "revert\n")

    def test_failed_revert_is_an_error_on_ci(self):
        with tempfile.TemporaryDirectory() as tmp:
            pit = make_pit(tmp, "#!/bin/sh\nexit 1\n")
            work = os.path.join(tmp, "work")
            os.makedirs(work)
            with macos(True):
                self.assertEqual(runner._unmount(pit, ["/x"], work, local=False), ["pit undercut --revert failed"])
                self.assertEqual(runner._unmount(pit, ["/x"], work, local=True), [])
                self.assertEqual(runner._unmount(pit, [], work, local=False), [])

    def test_drop_caches_runs_purge(self):
        calls = []
        with macos(True), mock.patch.object(runner, "_sudo", lambda args, local: calls.append(args)), \
                mock.patch.object(runner.subprocess, "run"):
            runner.drop_caches(True)
        self.assertEqual(calls, [["purge"]])


class RunCellMacosTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pit = make_pit(self.tmp.name, FAKE_PIT_MACOS)
        self.cell = os.path.join(self.tmp.name, "cell")
        os.makedirs(self.cell)
        with open(os.path.join(self.cell, "cell.json"), "w") as handle:
            json.dump(CELL_JSON, handle)
        with open(os.path.join(self.cell, "run.sh"), "w") as handle:
            handle.write(RUN_SH)
        self.out = os.path.join(self.tmp.name, "out")

    def test_run_on_macos(self):
        env = {"BENCH_RUNNER_LABEL": "macos-15"}
        with macos(True), mock.patch.dict(os.environ, env), \
                mock.patch.object(runner, "mac_mounts", lambda: []), \
                mock.patch.object(runner, "drop_caches", lambda local: None):
            code = runner.run_cell(
                self.cell, self.out, "t", 1, 1, local=True, keep_runs=True, fsync_seconds=0.05, pit_bin=self.pit,
            )
        self.assertEqual(code, 0)
        runs_dir = os.path.join(self.out, "work", "runs")
        seen = 0
        for name in sorted(os.listdir(runs_dir)):
            with open(os.path.join(runs_dir, name, "env.txt")) as handle:
                lib, preload, dyld, pit = handle.read().split("|")
            self.assertEqual((preload, dyld, pit), ("", "", self.pit))
            self.assertEqual(lib, "/lib/fake-nosync.dylib" if name.endswith("-nosync") else "")
            seen += 1
        self.assertEqual(seen, 4)
        runs = otlp.read_runs(os.path.join(self.out, "bench.otlp.jsonl"))
        self.assertTrue(all(r["runner_label"] == "macos-15" for r in runs))
        self.assertTrue(all(r["metric.tps"] == 123.5 for r in runs))
        with open(os.path.join(self.out, "job.json")) as handle:
            self.assertEqual(json.load(handle)["runner_label"], "macos-15")

    def test_harness_refuses_dyld_library(self):
        env = {"DYLD_INSERT_LIBRARIES": "/x/libnosync.dylib"}
        with mock.patch.dict(os.environ, env):
            code = runner.run_cell(self.cell, self.out, "t", 1, 1, local=True, pit_bin=self.pit)
        self.assertEqual(code, 1)


def mac_samples(cell, label, off_s, var_s, seed, tps=None):
    samples = make_samples(cell, 12, 2, off_s, var_s, 0.1, random.Random(seed), variant="nosync", suite="M")
    for s in samples:
        s["runner_label"] = label
        if tps is not None:
            s["metrics"] = {"tps": tps[0] if s["variant"] == "off" else tps[1]}
    return samples


class LabelSplitTest(unittest.TestCase):
    def test_two_labels_give_two_entries(self):
        samples = mac_samples("m-x", "macos-15", 10, 5, 1, tps=(100.0, 300.0))
        samples += mac_samples("m-x", "macos-15-intel", 40, 10, 2)
        out = stats.summarize(samples, "t", resamples=300, seed=1)
        entries = {e["runner_label"]: e for e in out["cells"] if e["cell"] == "m-x"}
        self.assertEqual(set(entries), {"macos-15", "macos-15-intel"})
        self.assertEqual(entries["macos-15"]["jobs"], 12)
        self.assertAlmostEqual(entries["macos-15"]["saved_s"]["median"], 5, delta=0.5)
        self.assertAlmostEqual(entries["macos-15-intel"]["saved_s"]["median"], 30, delta=0.5)
        self.assertEqual(entries["macos-15"]["metrics"], {"off": {"tps": 100.0}, "on": {"tps": 300.0}})
        self.assertNotIn("metrics", entries["macos-15-intel"])

    def test_one_label_keeps_the_linux_numbers(self):
        samples = make_samples("c", 12, 2, 10, 8, 0.1, random.Random(3))
        out = stats.summarize(samples, "t", resamples=300, seed=1)
        self.assertEqual([e["runner_label"] for e in out["cells"]], ["ubuntu-24.04"])
        self.assertEqual(out["cells"][0]["jobs"], 12)


class AggregateMetricsTest(unittest.TestCase):
    def test_metrics_go_into_the_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = os.path.join(tmp, "in", "bench-t-w1-m-x-macos-15-1")
            os.makedirs(folder)
            with open(os.path.join(folder, "job.json"), "w") as h:
                json.dump({"campaign": "t", "window": 1, "job_index": 1, "suite": "M", "cell": "m-x",
                           "runner_label": "macos-15", "pit_version": "0.3.1", "run_id": "9"}, h)
            attrs = {
                "pitcrew.bench.campaign": "t", "pitcrew.bench.window": 1, "pitcrew.bench.suite": "M",
                "pitcrew.bench.cell": "m-x", "pitcrew.bench.variant": "off", "pitcrew.bench.job_index": 1,
                "pitcrew.bench.block": 1, "pitcrew.bench.half": 1, "pitcrew.bench.position": 1,
                "pitcrew.bench.warmup": False, "pitcrew.bench.status": "ok", "pitcrew.bench.exit_code": 0,
                "pitcrew.bench.metric.tps": 99.5,
            }
            otlp.write_run(os.path.join(folder, "bench.otlp.jsonl"), {}, {"start_ns": 0, "end_ns": 10 ** 9, "attributes": attrs})
            out = os.path.join(tmp, "out")
            aggregate.aggregate(os.path.join(tmp, "in"), "t", out)
            with open(os.path.join(out, "samples.json")) as h:
                sample = json.load(h)["samples"][0]
        self.assertEqual(sample["metrics"], {"tps": 99.5})
        self.assertEqual(sample["runner_label"], "macos-15")


class RenderMacosTest(unittest.TestCase):
    CELLS = [
        {"id": "m-x", "suite": "M", "title": "X", "variants": ["off", "nosync"], "kind": "timed",
         "expected": {"nosync": "gain"}, "page": "macos", "runners": ["macos-15", "macos-15-intel"]},
    ]

    def results(self, tmp):
        samples = mac_samples("m-x", "macos-15", 10, 5, 1, tps=(100.0, 300.0))
        summary = stats.summarize(samples, "fx", resamples=300, seed=1, now="2026-12-10T10:00:00Z")
        base = os.path.join(tmp, "fx")
        os.makedirs(base)
        with open(os.path.join(base, "summary.json"), "w") as h:
            json.dump(summary, h)
        with open(os.path.join(base, "MANIFEST.json"), "w") as h:
            json.dump({"pit_version": "0.3.1", "runner_label": "ubuntu-24.04"}, h)
        with open(os.path.join(tmp, "latest.json"), "w") as h:
            json.dump({"campaign": "fx"}, h)
        return render.Results(tmp, {"runner_label": "ubuntu-24.04"})

    def test_page_has_one_table_for_each_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = self.results(tmp)
            page = render.render_macos(self.CELLS, res)
            index = render.render_index(self.CELLS, res)
        mac15 = page.split("## macos-15\n")[1].split("## macos-15-intel")[0]
        intel = page.split("## macos-15-intel\n")[1]
        row = [l for l in mac15.split("\n") if "`m-x`" in l][0]
        self.assertIn("runner macos-15", row)
        self.assertIn("12 / 48", row)
        self.assertIn("tps: off p50 100.00, variant p50 300.00", mac15)
        row = [l for l in intel.split("\n") if "`m-x`" in l][0]
        self.assertIn("Not measured", row)
        self.assertIn("see macOS page", index)


class CheckMacosTest(unittest.TestCase):
    WORKFLOW = """\
jobs:
  macos:
    strategy:
      matrix:
        runner: [macos-15, macos-26]
    steps:
      - uses: ./.github/actions/cell
        with:
          cell: cells/M/m-x
"""

    def root(self, tmp, workflow, runners):
        os.makedirs(os.path.join(tmp, ".github", "workflows"))
        if workflow is not None:
            with open(os.path.join(tmp, ".github", "workflows", "suite-macos.yml"), "w") as h:
                h.write(workflow)
        return [{"id": "m-x", "suite": "M", "runners": runners}]

    def test_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            cells = self.root(tmp, self.WORKFLOW, ["macos-15", "macos-26"])
            self.assertEqual(check.check_macos(tmp, cells), [])

    def test_other_labels_and_missing_cell(self):
        with tempfile.TemporaryDirectory() as tmp:
            cells = self.root(tmp, self.WORKFLOW.replace("cells/M/m-x", "cells/M/m-y"), ["macos-15"])
            errors = check.check_macos(tmp, cells)
        self.assertEqual(len(errors), 2)

    def test_no_workflow(self):
        with tempfile.TemporaryDirectory() as tmp:
            cells = self.root(tmp, None, ["macos-15"])
            self.assertEqual(len(check.check_macos(tmp, cells)), 1)

    def test_repository_is_consistent(self):
        self.assertEqual(check.check_cells(), [])


if __name__ == "__main__":
    unittest.main()
