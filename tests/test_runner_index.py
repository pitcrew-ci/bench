# SPDX-License-Identifier: Apache-2.0
import json
import os
import re
import shutil
import subprocess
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


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def write_job(root, run_id, index, label, rate, snap, day="2026-01-02", extra=None):
    folder = os.path.join(root, "census-%s-%s" % (run_id, index))
    os.makedirs(folder)
    record = {"schema": "pitcrew.census/v1", "run_id": run_id, "run_attempt": "1", "job_index": index,
              "runner_label": label, "pit_version": "0.0.1", "image_version": "20260101.1",
              "date": day, "fsync_rate": rate}
    record.update(extra or {})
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


def write_json(folder, name, record):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, name), "w") as handle:
        json.dump(record, handle)


def write_run(root, run_id, created):
    """The file that scripts/collect-census.sh writes for each run."""
    write_json(os.path.join(root, run_id), "run.json",
               {"schema": "pitcrew.census-run/v1", "run_id": run_id, "created": created})


def write_plan(root, run_id, counts):
    """The file that the plan job of census.yml uploads."""
    write_json(os.path.join(root, run_id, "census-plan-%s-1" % run_id), "plan.json",
               {"schema": "pitcrew.census-plan/v1", "run_id": run_id,
                "jobs_expected": [{"runner_label": l, "jobs": n} for l, n in counts]})


def read(path):
    with open(path) as handle:
        return handle.read()


class FixRoundOneTest(unittest.TestCase):
    """Tests for the findings I-1 to I-5 of the R2 review."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.inp = os.path.join(self.tmp.name, "in")
        self.days = os.path.join(self.tmp.name, "days")
        os.makedirs(self.inp)

    def index(self, dirs):
        return runner_index.build(dirs, generated_at="2026-01-05T00:00:00Z", bench_commit="c" * 40)

    # I-1
    def test_run_over_two_dates_is_in_one_day_file_and_a_second_collect_is_the_same(self):
        write_run(self.inp, "11", "2026-01-02")
        write_job(os.path.join(self.inp, "11"), "11", 1, "ubuntu-24.04", 100, snapshot(), day="2026-01-02")
        write_job(os.path.join(self.inp, "11"), "11", 2, "ubuntu-24.04", 200, snapshot(day="2026-01-03"),
                  day="2026-01-03")
        paths = runner_index.write_day_records([self.inp], self.days)
        self.assertEqual([os.path.basename(p) for p in paths], ["2026-01-02.json"])
        first = read(paths[0])
        runner_index.write_day_records([self.inp], self.days)
        self.assertEqual(sorted(os.listdir(self.days)), ["2026-01-02.json"])
        self.assertEqual(read(paths[0]), first)
        index = self.index([self.days])
        self.assertEqual(index["labels"][0]["jobs"], 2)
        self.assertEqual(index["labels"][0]["date_first"], "2026-01-02")
        self.assertEqual(index["labels"][0]["date_last"], "2026-01-02")

    def test_a_collect_after_one_artifact_expired_keeps_the_old_job(self):
        write_run(self.inp, "11", "2026-01-02")
        for i in (1, 2):
            write_job(os.path.join(self.inp, "11"), "11", i, "ubuntu-24.04", 100 * i, snapshot())
        runner_index.write_day_records([self.inp], self.days)
        before = read(os.path.join(self.days, "2026-01-02.json"))
        shutil.rmtree(os.path.join(self.inp, "11", "census-11-2"))
        runner_index.write_day_records([self.inp], self.days)
        self.assertEqual(read(os.path.join(self.days, "2026-01-02.json")), before)

    # I-2
    def test_day_records_keep_each_kernel_and_image_with_counts(self):
        two = snapshot()
        two["os"]["kernel_release"] = "6.1.0-other"
        two["meta"]["image_version"] = "20260108.2"
        write_job(self.inp, "11", 1, "ubuntu-24.04", 100, snapshot())
        write_job(self.inp, "11", 2, "ubuntu-24.04", 110, snapshot())
        write_job(self.inp, "11", 3, "ubuntu-24.04", 120, two)
        direct = self.index([self.inp])
        runner_index.write_day_records([self.inp], self.days)
        again = self.index([self.days])
        self.assertEqual(again["labels"], direct["labels"])
        label = again["labels"][0]
        self.assertEqual(label["image_versions"], {"20260101.1": 2, "20260108.2": 1})
        host = label["host_types"][0]
        self.assertEqual(host["kernel_releases"], ["6.0.0-fixture", "6.1.0-other"])
        self.assertEqual(host["values"]["kernel_release"],
                         [{"value": "6.0.0-fixture", "jobs": 2}, {"value": "6.1.0-other", "jobs": 1}])
        self.assertEqual(host["values"]["image_version"],
                         [{"value": "20260101.1", "jobs": 2}, {"value": "20260108.2", "jobs": 1}])

    # I-3
    def fake_gh(self, runs, artifacts):
        """Put a gh stub first in PATH. It lists the runs and copies the artifacts of a run."""
        bindir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bindir)
        with open(os.path.join(self.tmp.name, "runs.json"), "w") as handle:
            json.dump(runs, handle)
        stub = os.path.join(bindir, "gh")
        with open(stub, "w") as handle:
            handle.write("""#!/usr/bin/env bash
set -eu
if [ "$1 $2" = "run list" ]; then cat "$FAKE_ROOT/runs.json"; exit 0; fi
if [ "$1 $2" = "run download" ]; then
  echo "$3" >> "$FAKE_ROOT/downloads.txt"
  if [ -d "$FAKE_ROOT/art/$3" ]; then cp -r "$FAKE_ROOT/art/$3/." "$5/"; exit 0; fi
  echo "${FAKE_GH_MSG:-no artifact matches any of the names or patterns provided}" >&2; exit 1
fi
exit 3
""")
        os.chmod(stub, 0o755)
        for run_id in artifacts:
            write_job(os.path.join(self.tmp.name, "art", run_id), run_id, 1, "ubuntu-24.04", 100, snapshot())
        env = dict(os.environ, FAKE_ROOT=self.tmp.name, PATH=bindir + os.pathsep + os.environ["PATH"])
        return env

    def test_collect_skips_a_run_with_no_artifact_and_keeps_cancelled_runs(self):
        if shutil.which("bash") is None:
            self.skipTest("no bash")
        runs = [{"databaseId": 21, "createdAt": "2026-01-02T05:37:00Z", "conclusion": "cancelled"},
                {"databaseId": 22, "createdAt": "2026-01-03T05:37:00Z", "conclusion": "failure"},
                {"databaseId": 23, "createdAt": "2026-01-04T05:37:00Z", "conclusion": "success"}]
        env = self.fake_gh(runs, ["21", "23"])
        dest = os.path.join(self.tmp.name, "dl")
        result = subprocess.run(["bash", os.path.join(ROOT, "scripts", "collect-census.sh"), "29", dest],
                                env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("run 22 has no census artifact", result.stderr)
        self.assertIn("1 runs with no artifact", result.stdout)
        self.assertEqual(read(os.path.join(self.tmp.name, "downloads.txt")).split(), ["21", "22", "23"])
        for run_id, day in (("21", "2026-01-02"), ("22", "2026-01-03"), ("23", "2026-01-04")):
            with open(os.path.join(dest, run_id, "run.json")) as handle:
                self.assertEqual(json.load(handle)["created"], day)
        runner_index.write_day_records([dest], self.days)
        self.assertEqual(sorted(os.listdir(self.days)), ["2026-01-02.json", "2026-01-03.json", "2026-01-04.json"])
        with open(os.path.join(self.days, "2026-01-03.json")) as handle:
            self.assertEqual(json.load(handle)["runs"][0]["status"], "no artifact")
        index = self.index([self.days])
        self.assertEqual([(s["run_id"], s["status"]) for s in index["sources"]],
                         [("21", "ok"), ("22", "no artifact"), ("23", "ok")])
        self.assertEqual(index["labels"][0]["jobs"], 2)

    # I-4
    def test_missing_jobs_are_counted_from_the_plan(self):
        write_run(self.inp, "11", "2026-01-02")
        write_plan(self.inp, "11", [("ubuntu-24.04", 3), ("macos-26", 1)])
        run_dir = os.path.join(self.inp, "11")
        write_job(run_dir, "11", 1, "ubuntu-24.04", 100, snapshot())
        write_job(run_dir, "11", 2, "ubuntu-24.04", None, None)
        direct = self.index([self.inp])
        runner_index.write_day_records([self.inp], self.days)
        with open(os.path.join(self.days, "2026-01-02.json")) as handle:
            day = json.load(handle)
        self.assertEqual(day["runs"][0]["labels"], [
            {"runner_label": "macos-26", "jobs_expected": 1, "jobs_received": 0, "jobs_missing": 1},
            {"runner_label": "ubuntu-24.04", "jobs_expected": 3, "jobs_received": 2, "jobs_missing": 1}])
        for index in (direct, self.index([self.days])):
            label = index["labels"][0]
            self.assertEqual((label["jobs"], label["jobs_expected"], label["jobs_missing"]), (1, 3, 1))
            self.assertEqual(index["coverage"], [
                {"runner_label": "macos-26", "jobs_expected": 1, "jobs_received": 0, "jobs_missing": 1},
                {"runner_label": "ubuntu-24.04", "jobs_expected": 3, "jobs_received": 2, "jobs_missing": 1}])
            self.assertEqual(index["no_snapshot"], [{"runner_label": "ubuntu-24.04", "jobs": 1}])

    def test_census_workflow_uploads_what_it_has(self):
        text = read(os.path.join(ROOT, ".github", "workflows", "census.yml"))
        steps = re.split(r"\n      - ", text)

        def step(name):
            found = [s for s in steps if "name: " + name in s]
            self.assertEqual(len(found), 1, name)
            return found[0]

        telemetry = step("Telemetry snapshot")
        self.assertRegex(telemetry, r"\n        timeout-minutes: [12]\n")
        self.assertIn("\n        continue-on-error: true\n", telemetry)
        for name in ("Census record and fsync rate", "Upload the census files"):
            self.assertIn("\n        if: ${{ !cancelled() }}\n", step(name))
        self.assertIn("plan.json", text)
        self.assertNotIn(".conclusion", read(os.path.join(ROOT, "scripts", "collect-census.sh")))

    # I-5
    def assert_refused(self, dirs):
        out = os.path.join(self.tmp.name, "out", "runner-index.json")
        with self.assertRaises(runner_index.PrivacyError):
            runner_index.write(dirs, out, generated_at="2026-01-05T00:00:00Z", bench_commit="c" * 40)
        self.assertFalse(os.path.exists(out))

    def test_free_text_in_a_census_field_fails_the_build(self):
        cases = [
            {"run_id": "11 x"},
            {"pit_version": "John Smith laptop"},
            {"date": "John Smith"},
            {"runner_label": "John Smith laptop"},
            {"job_index": "John"},
        ]
        for number, extra in enumerate(cases):
            with self.subTest(extra=extra):
                inp = os.path.join(self.tmp.name, "case%d" % number)
                write_job(inp, "11", 1, "ubuntu-24.04", 100, snapshot(), extra=extra)
                self.assert_refused([inp])

    def test_ubuntu_2604_job_is_indexed(self):
        write_job(self.inp, "11", 1, "ubuntu-26.04", 100, snapshot())
        index = runner_index.build([self.inp], generated_at="T", bench_commit="c")
        self.assertIn("ubuntu-26.04", [e["runner_label"] for e in index["labels"]])

    def test_ubuntu_2604_arm_not_measured_when_absent(self):
        write_job(self.inp, "11", 1, "ubuntu-24.04", 100, snapshot())
        index = runner_index.build([self.inp], generated_at="T", bench_commit="c")
        self.assertIn("ubuntu-26.04-arm", index["not_measured"])

    def test_unknown_label_still_rejected(self):
        write_job(self.inp, "11", 1, "ubuntu-28.04", 100, snapshot())
        self.assert_refused([self.inp])

    def test_label_of_a_job_with_no_snapshot_is_checked(self):
        write_job(self.inp, "11", 1, "Jane Doe", None, None)
        self.assert_refused([self.inp])

    def test_free_text_in_a_snapshot_field_fails_the_build(self):
        for field, section, value in (("image_version", "meta", "John_Smith_laptop"),
                                      ("start_utc", "meta", "John Smith laptop"),
                                      ("probe_version", "meta", "John Smith laptop")):
            with self.subTest(field=field):
                inp = os.path.join(self.tmp.name, field)
                snap = snapshot()
                snap[section][field] = value
                write_job(inp, "11", 1, "ubuntu-24.04", 100, snap)
                self.assert_refused([inp])

    def test_free_text_in_a_campaign_job_fails_the_build(self):
        for key, value in (("campaign", "John Smith laptop"), ("run_id", "John"), ("window", "Jane")):
            with self.subTest(key=key):
                folder = os.path.join(self.tmp.name, key, "bench-1")
                record = {"campaign": "2026-12-pit-0.3.1", "window": 1, "run_id": "11",
                          "runner_label": "ubuntu-24.04", "pit_version": "0.3.1", "fsync_rate_start": 100}
                record[key] = value
                write_json(folder, "job.json", record)
                write_job(folder, "x", 0, "ubuntu-24.04", 1, snapshot())
                os.remove(os.path.join(folder, "census-x-0", "census.json"))
                shutil.move(os.path.join(folder, "census-x-0", "pit.otlp.jsonl"), folder)
                self.assert_refused([os.path.join(self.tmp.name, key)])

    def test_hand_edit_of_a_day_record_fails_the_build(self):
        write_job(self.inp, "11", 1, "ubuntu-24.04", 100, snapshot())
        runner_index.write_day_records([self.inp], self.days)
        path = os.path.join(self.days, "2026-01-02.json")
        good = read(path)
        edits = [
            lambda d: d["runs"][0]["hosts"][0]["facts"].update(kernel_release="John Smith laptop"),
            lambda d: d["runs"][0]["hosts"][0]["facts"].update(owner="John Smith laptop"),
            lambda d: d["runs"][0].update(note="John Smith laptop"),
            lambda d: d["runs"][0]["hosts"][0]["facts"]["cpu"].update(serial=12345),
            lambda d: d["runs"][0].update(run_id="John"),
        ]
        for number, edit in enumerate(edits):
            with self.subTest(number=number):
                record = json.loads(good)
                edit(record)
                with open(path, "w") as handle:
                    json.dump(record, handle)
                self.assert_refused([self.days])

    # Round 2, N-1
    def test_day_record_holds_no_job_index(self):
        write_run(self.inp, "11", "2026-01-02")
        write_plan(self.inp, "11", [("ubuntu-24.04", 4)])
        run_dir = os.path.join(self.inp, "11")
        write_job(run_dir, "11", 701, "ubuntu-24.04", 100, snapshot())
        write_job(run_dir, "11", 702, "ubuntu-24.04", 200, snapshot())
        write_job(run_dir, "11", 703, "ubuntu-24.04", None, None)
        paths = runner_index.write_day_records([self.inp], self.days)
        record = json.loads(read(paths[0]))
        numbers, keys = [], set()

        def walk(value):
            if isinstance(value, dict):
                keys.update(value)
                for item in value.values():
                    walk(item)
            elif isinstance(value, list):
                for item in value:
                    walk(item)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                numbers.append(value)

        walk(record)
        for number in (701, 702, 703):
            self.assertNotIn(number, numbers)
        self.assertFalse(keys & {"job", "job_index", "index", "job_id"}, keys)
        run = record["runs"][0]
        self.assertEqual([(h["jobs"], h["rates"]) for h in run["hosts"]], [(2, [100.0, 200.0])])
        self.assertEqual(run["skipped"], [{"runner_label": "ubuntu-24.04", "reason": "no snapshot", "jobs": 1}])
        self.assertEqual(run["labels"], [{"runner_label": "ubuntu-24.04", "jobs_expected": 4, "jobs_received": 3,
                                          "jobs_missing": 1}])

    def test_a_run_with_more_jobs_replaces_the_stored_run(self):
        write_run(self.inp, "11", "2026-01-02")
        run_dir = os.path.join(self.inp, "11")
        write_job(run_dir, "11", 1, "ubuntu-24.04", 100, snapshot())
        runner_index.write_day_records([self.inp], self.days)
        # A re-run of a failed job adds a second artifact to the run.
        write_job(run_dir, "11", 2, "ubuntu-24.04", 200, snapshot())
        runner_index.write_day_records([self.inp], self.days)
        with open(os.path.join(self.days, "2026-01-02.json")) as handle:
            run = json.load(handle)["runs"][0]
        self.assertEqual([(h["jobs"], h["rates"]) for h in run["hosts"]], [(2, [100.0, 200.0])])
        self.assertEqual(self.index([self.days])["labels"][0]["jobs"], 2)

    # Round 2, range checks
    def test_a_large_number_fails_the_build(self):
        epoch_ms = 1796415012646
        inp = os.path.join(self.tmp.name, "index")
        write_job(inp, "11", epoch_ms, "ubuntu-24.04", 100, snapshot())
        self.assert_refused([inp])
        inp = os.path.join(self.tmp.name, "plan")
        write_plan(inp, "11", [("ubuntu-24.04", epoch_ms)])
        write_job(os.path.join(inp, "11"), "11", 1, "ubuntu-24.04", 100, snapshot())
        self.assert_refused([inp])
        write_job(self.inp, "11", 1, "ubuntu-24.04", 100, snapshot())
        runner_index.write_day_records([self.inp], self.days)
        path = os.path.join(self.days, "2026-01-02.json")
        good = read(path)
        for edit in (lambda r: r["hosts"][0].update(jobs=epoch_ms),
                     lambda r: r["hosts"][0].update(rates=[float(epoch_ms)]),
                     lambda r: r["labels"][0].update(jobs_received=epoch_ms)):
            with self.subTest():
                record = json.loads(good)
                edit(record["runs"][0])
                with open(path, "w") as handle:
                    json.dump(record, handle)
                self.assert_refused([self.days])

    # Round 2, gh errors
    def test_collect_fails_on_a_download_error_that_is_not_a_missing_artifact(self):
        if shutil.which("bash") is None:
            self.skipTest("no bash")
        runs = [{"databaseId": 21, "createdAt": "2026-01-02T05:37:00Z"},
                {"databaseId": 22, "createdAt": "2026-01-03T05:37:00Z"}]
        script = os.path.join(ROOT, "scripts", "collect-census.sh")
        env = self.fake_gh(runs, ["21"])
        dest = os.path.join(self.tmp.name, "dl")
        env["FAKE_GH_MSG"] = "HTTP 403: API rate limit exceeded"
        result = subprocess.run(["bash", script, "29", dest], env=env, capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("HTTP 403: API rate limit exceeded", result.stderr)
        self.assertNotIn("has no census artifact", result.stderr)
        # gh gives this text when each artifact of the run has expired.
        env["FAKE_GH_MSG"] = "no valid artifacts found to download"
        result = subprocess.run(["bash", script, "29", dest], env=env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("run 22 has no census artifact", result.stderr)

    def test_every_string_of_the_index_has_a_pattern(self):
        write_job(self.inp, "11", 1, "ubuntu-24.04", 100, snapshot())
        index = self.index([self.inp])
        runner_index.validate_index(index)
        index["labels"][0]["note"] = "John Smith laptop"
        with self.assertRaises(runner_index.PrivacyError):
            runner_index.validate_index(index)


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
