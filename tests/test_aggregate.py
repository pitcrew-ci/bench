# SPDX-License-Identifier: Apache-2.0
import json
import os
import shutil
import tempfile
import unittest

from bench import aggregate

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "artifacts")


def copy_tree(src, dst):
    os.makedirs(dst)
    for name in os.listdir(src):
        path = os.path.join(src, name)
        if os.path.isdir(path):
            copy_tree(path, os.path.join(dst, name))
        else:
            shutil.copyfile(path, os.path.join(dst, name))


class AggregateTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.inp = os.path.join(self.tmp.name, "in")
        copy_tree(FIXTURES, self.inp)
        self.out = os.path.join(self.tmp.name, "out")

    def load(self, name):
        with open(os.path.join(self.out, name), encoding="utf-8") as handle:
            return json.load(handle)

    def test_two_folders_give_the_sum_of_runs(self):
        aggregate.aggregate(self.inp, "fx", self.out)
        samples = self.load("samples.json")["samples"]
        self.assertEqual(len(samples), 20)
        self.assertEqual({s["job_id"] for s in samples}, {"1-1-1001", "1-2-1002"})
        keys = {
            "campaign", "window", "suite", "cell", "variant", "job_index", "job_id", "block",
            "half", "position", "warmup", "status", "exit_code", "duration_s", "nosync_calls",
            "fsync_rate", "runner_label", "pit_version",
        }
        self.assertEqual(set(samples[0]), keys)

    def test_failed_run_is_in_samples(self):
        path = os.path.join(self.inp, "bench-fx-w1-cell-echo-1", "bench.otlp.jsonl")
        with open(path) as handle:
            lines = handle.read().splitlines()
        data = json.loads(lines[0])
        for attr in data["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["attributes"]:
            if attr["key"] == "pitcrew.bench.status":
                attr["value"] = {"stringValue": "failed"}
            if attr["key"] == "pitcrew.bench.exit_code":
                attr["value"] = {"intValue": "3"}
        lines[0] = json.dumps(data)
        with open(path, "w") as handle:
            handle.write("\n".join(lines) + "\n")
        aggregate.aggregate(self.inp, "fx", self.out)
        samples = self.load("samples.json")["samples"]
        failed = [s for s in samples if s["status"] == "failed"]
        self.assertEqual(len(failed), 1)
        self.assertEqual(failed[0]["exit_code"], 3)

    def test_folder_without_job_json_is_skipped(self):
        os.makedirs(os.path.join(self.inp, "broken"))
        with open(os.path.join(self.inp, "broken", "bench.otlp.jsonl"), "w"):
            pass
        aggregate.aggregate(self.inp, "fx", self.out)
        manifest = self.load("MANIFEST.json")
        self.assertEqual(manifest["skipped"], [{"folder": "broken", "reason": "no job.json"}])
        self.assertEqual(manifest["artifacts"], 2)

    def test_run_folder_with_many_artifacts_counts_each_artifact(self):
        # gh run download puts each artifact of a run into its own folder: in/<run id>/<artifact>/.
        run = os.path.join(self.inp, "1001")
        os.makedirs(run)
        for name in sorted(os.listdir(self.inp)):
            if name != "1001":
                shutil.move(os.path.join(self.inp, name), os.path.join(run, name))
        os.makedirs(os.path.join(run, "bench-fx-w1-broken-3"))
        with open(os.path.join(run, "bench-fx-w1-broken-3", "pit.otlp.jsonl"), "w"):
            pass
        aggregate.aggregate(self.inp, "fx", self.out)
        manifest = self.load("MANIFEST.json")
        self.assertEqual(manifest["artifacts"], 2)
        self.assertEqual(manifest["samples"], 20)
        self.assertEqual(
            manifest["skipped"],
            [{"folder": os.path.join("1001", "bench-fx-w1-broken-3"), "reason": "no job.json"}],
        )

    def test_empty_folder_is_skipped(self):
        os.makedirs(os.path.join(self.inp, "2002"))
        aggregate.aggregate(self.inp, "fx", self.out)
        manifest = self.load("MANIFEST.json")
        self.assertEqual(manifest["skipped"], [{"folder": "2002", "reason": "no job.json"}])
        self.assertEqual(manifest["artifacts"], 2)

    def test_runner_facts_count_fields_only(self):
        aggregate.aggregate(self.inp, "fx", self.out)
        facts = self.load("runners.json")
        self.assertEqual(facts["snapshots"], 2)
        self.assertEqual(facts["memory_mb"], {"16000": 2})
        self.assertEqual(facts["kernel"], {"6.0.0-fixture": 2})
        self.assertEqual(facts["image_version"], {"20260101.1": 2})
        self.assertEqual(sum(facts["cpu_model"].values()), 2)
        self.assertGreater(facts["fsync_rate"]["max"], 0)

    def test_manifest_has_versions(self):
        aggregate.aggregate(self.inp, "fx", self.out)
        manifest = self.load("MANIFEST.json")
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bench.lock.json")) as handle:
            self.assertEqual(manifest["pit_version"], json.load(handle)["pit_version"])
        self.assertEqual(manifest["workflow_run_ids"], ["1001", "1002"])

    def test_manifest_has_the_runs_of_the_collect_report(self):
        report = os.path.join(self.tmp.name, "collect.json")
        runs = [{"run_id": "1001", "title": "campaign fx w1", "attempt": 2, "conclusion": "success",
                 "bench_artifacts": 3, "unique_names": 2, "downloaded": 2, "superseded": 1}]
        with open(report, "w") as handle:
            json.dump({"runs": runs}, handle)
        aggregate.aggregate(self.inp, "fx", self.out, collect_report=report)
        self.assertEqual(self.load("MANIFEST.json")["runs"], runs)

    def test_manifest_without_a_collect_report_has_no_runs(self):
        aggregate.aggregate(self.inp, "fx", self.out)
        self.assertEqual(self.load("MANIFEST.json")["runs"], [])

if __name__ == "__main__":
    unittest.main()
