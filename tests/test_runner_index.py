# SPDX-License-Identifier: Apache-2.0
import json
import os
import tempfile
import unittest

from bench import census, cli, runner_index


def kv(mapping):
    values = []
    for key, value in mapping.items():
        if isinstance(value, dict):
            body = {"kvlistValue": {"values": kv(value)}}
        elif isinstance(value, list):
            body = {"arrayValue": {"values": [{"kvlistValue": {"values": kv(v)}} for v in value]}}
        elif isinstance(value, bool):
            body = {"boolValue": value}
        else:
            body = {"stringValue": str(value)}
        values.append({"key": key, "value": body})
    return values


def snapshot(model="Fixture CPU A", nproc=4, mb=16000, disk="Fixture Disk", label_arch="X64", day="2026-01-02"):
    return {
        "meta": {"runner_arch": label_arch, "clock_resolution_ms": 1, "start_utc": day + "T03:04:05Z",
                 "image_version": "20260101.1", "start_ms": 1},
        "cpu": {"model": model, "vendor": "FixtureVendor", "nproc": nproc, "isa_level": "x86-64-v3",
                "lscpu_l3_cache": "32 MiB (1 instance)", "lscpu_thread_s_per_core": 2,
                "lscpu_hypervisor_vendor": "Fixture", "flags": "a b c"},
        "memory": {"total_mb": mb, "swap_total_mb": 1000},
        "disk": {"block_devices": [{"driver": "sd", "model": disk, "rotational": False, "size_mb": 100}],
                 "filesystems": [{"mount": "root", "fstype": "ext4", "size_mb": 90}]},
        "virt": {"vm": "fixture", "dmi_sys_vendor": "Fixture Corp", "dmi_product_name": "Fixture VM"},
        "os": {"kernel_release": "6.0.0-fixture"},
        "clock": {"clocksource": "tsc"},
        "timing": {"boot_ms": 5},
    }


def write_job(root, run_id, index, label, rate, snap, day="2026-01-02"):
    folder = os.path.join(root, "census-%s-%s" % (run_id, index))
    os.makedirs(folder)
    record = {"schema": "pitcrew.census/v1", "run_id": run_id, "run_attempt": "1", "job_index": index,
              "runner_label": label, "pit_version": "0.0.1", "image_version": "20260101.1",
              "date": day, "fsync_rate": rate}
    with open(os.path.join(folder, "census.json"), "w") as handle:
        json.dump(record, handle)
    if snap is not None:
        body = {"kvlistValue": {"values": kv(snap)}}
        line = {"resourceLogs": [{"scopeLogs": [{"logRecords": [
            {"eventName": "pitcrew.telemetry.snapshot", "body": body}]}]}]}
        with open(os.path.join(folder, "pit.otlp.jsonl"), "w") as handle:
            handle.write(json.dumps(line) + "\n")


class RunnerIndexTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.inp = os.path.join(self.tmp.name, "in")
        os.makedirs(self.inp)

    def build(self):
        return runner_index.build([self.inp], generated_at="T", bench_commit="c")

    def fill(self):
        for i in range(12):
            write_job(self.inp, "11", i, "ubuntu-24.04", 1000 + i, snapshot())
        for i in range(12, 15):
            write_job(self.inp, "11", i, "ubuntu-24.04", 500 + i, snapshot(model="Fixture CPU B"))
        write_job(self.inp, "11", 20, "macos-15", 90, snapshot(label_arch="ARM64"))
        write_job(self.inp, "11", 21, "macos-26", None, None)

    def test_shares_and_percentiles(self):
        self.fill()
        index = self.build()
        self.assertEqual(index["schema"], "pitcrew.runner-index/v1")
        label = index["labels"][0]
        self.assertEqual(label["jobs"], 15)
        first, second = label["host_types"]
        self.assertEqual(first["id"], "ubuntu-24.04/fixture-a/4c/16g/fixture-disk")
        self.assertEqual(first["seen"]["jobs"], 12)
        self.assertAlmostEqual(first["seen"]["share"], 0.8)
        self.assertEqual(first["seen"]["by_source"], [{"run_id": "11", "jobs": 12, "of": 15}])
        self.assertEqual(first["metrics"]["fsync_rate"]["n"], 12)
        self.assertEqual(first["metrics"]["fsync_rate"]["p50"], 1005.5)
        self.assertIsNotNone(first["metrics"]["fsync_rate"]["p95"])
        self.assertIsNone(second["metrics"]["fsync_rate"]["p50"])
        self.assertIsNone(second["metrics"]["fsync_rate"]["p95"])
        self.assertEqual(second["metrics"]["fsync_rate"]["min"], 512)
        self.assertEqual(label["comparisons"][0]["verdict"], "not measured")

    def test_macos_is_separate_and_no_snapshot_is_counted(self):
        self.fill()
        index = self.build()
        self.assertEqual([e["runner_label"] for e in index["labels"]], ["ubuntu-24.04"])
        self.assertEqual([e["runner_label"] for e in index["macos"]["labels"]], ["macos-15"])
        self.assertIn("not comparable", index["macos"]["note"])
        self.assertEqual(index["no_snapshot"], [{"runner_label": "macos-26", "jobs": 1}])
        self.assertIn("ubuntu-24.04-arm", index["not_measured"])
        self.assertIn("macos-26", index["not_measured"])
        self.assertNotIn("ubuntu-24.04", index["not_measured"])

    def test_same_job_counts_once(self):
        write_job(self.inp, "11", 1, "ubuntu-24.04", 10, snapshot())
        copy = os.path.join(self.inp, "copy")
        os.makedirs(copy)
        for name in os.listdir(os.path.join(self.inp, "census-11-1")):
            with open(os.path.join(self.inp, "census-11-1", name)) as src, open(os.path.join(copy, name), "w") as dst:
                dst.write(src.read())
        self.assertEqual(self.build()["labels"][0]["jobs"], 1)

    def test_comparison_needs_n_and_two_dates(self):
        for i in range(25):
            write_job(self.inp, "11", i, "ubuntu-24.04", 1000 + i, snapshot(), day="2026-01-02")
            write_job(self.inp, "12", i, "ubuntu-24.04", 2000 + i, snapshot(model="Fixture CPU B", day="2026-01-03"),
                      day="2026-01-03")
        index = runner_index.build([self.inp], generated_at="T", bench_commit="c")
        comp = index["labels"][0]["comparisons"][0]
        self.assertEqual(comp["verdict"], "faster")
        self.assertGreater(comp["ci95"][0], 1)

    def test_output_has_no_time_or_key_of_a_vm(self):
        self.fill()
        text = json.dumps(self.build())
        for word in ("boot_ms", "start_ms", "start_utc", "03:04:05", "flags"):
            self.assertNotIn(word, text)

    def test_deterministic(self):
        self.fill()
        self.assertEqual(self.build(), self.build())

    def test_bad_cpu_model_fails_the_build(self):
        write_job(self.inp, "11", 1, "ubuntu-24.04", 10, snapshot(model="Fixture <script> /home/x"))
        with self.assertRaises(runner_index.PrivacyError):
            self.build()

    def test_scan_finds_forbidden_patterns(self):
        for text in ("10.1.2.3", "aa:bb:cc:dd:ee:ff", "a@b.example", "/home/user", "ghp_" + "a" * 20,
                     "12345678-1234-1234-1234-123456789abc", "runner-abc123"):
            with self.assertRaises(runner_index.PrivacyError, msg=text):
                runner_index.scan_text('{"x": "%s"}' % text)
        runner_index.scan_text('{"x": "7.0.0-1020-azure 20261129.29.1"}')

    def test_day_records_give_the_same_index_and_merge(self):
        self.fill()
        direct = self.build()
        days = os.path.join(self.tmp.name, "days")
        paths = runner_index.write_day_records([self.inp], days)
        self.assertEqual([os.path.basename(p) for p in paths], ["2026-01-02.json"])
        with open(paths[0]) as handle:
            text = handle.read()
        self.assertNotIn("03:04:05", text)
        self.assertNotIn('"job_id"', text)
        again = runner_index.build([days], generated_at="T", bench_commit="c")
        self.assertEqual(again["labels"], direct["labels"])
        self.assertEqual(again["no_snapshot"], direct["no_snapshot"])
        # Artifacts of another run on the same day join the old run.
        other = os.path.join(self.tmp.name, "in2")
        os.makedirs(other)
        write_job(other, "12", 1, "ubuntu-24.04", 77, snapshot())
        runner_index.write_day_records([other], days)
        merged = runner_index.build([days], generated_at="T", bench_commit="c")
        self.assertEqual(merged["labels"][0]["jobs"], 16)
        self.assertEqual(len(merged["sources"]), 2)

    def test_cli_runner_index_writes_the_file(self):
        self.fill()
        out = os.path.join(self.tmp.name, "r", "runner-index.json")
        self.assertEqual(cli.main(["runner-index", self.inp, "--out", out]), 0)
        with open(out) as handle:
            self.assertEqual(json.load(handle)["schema"], "pitcrew.runner-index/v1")


class CensusTest(unittest.TestCase):
    def test_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            record = census.write(tmp, "55", 3, "ubuntu-24.04", "0.0.1", seconds=0.05)
            self.assertEqual(record["job_id"], "55-3")
            with open(os.path.join(tmp, "census.json")) as handle:
                saved = json.load(handle)
            self.assertGreater(saved["fsync_rate"], 0)
            self.assertEqual(saved["runner_label"], "ubuntu-24.04")


if __name__ == "__main__":
    unittest.main()
