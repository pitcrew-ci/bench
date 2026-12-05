# SPDX-License-Identifier: Apache-2.0
import json
import os
import subprocess
import tempfile
import unittest

from bench import collect

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "collect.sh")

FAKE_GH = """#!/usr/bin/env python3
import io, json, os, sys, zipfile
args = sys.argv[1:]
# FAKE_ARTIFACTS maps a run id to its artifacts: [[name, expired, id, created_at], ...].
# The id and the time are optional. The default is one artifact.
artifacts = json.loads(os.environ.get("FAKE_ARTIFACTS", "{}"))
def of(run):
    rows = []
    for number, item in enumerate(artifacts.get(run, [["bench-x", False]])):
        name, expired = item[0], item[1]
        ident = item[2] if len(item) > 2 else int(run) * 1000 + number
        created = item[3] if len(item) > 3 else "2026-12-01T00:00:00Z"
        rows.append({"id": ident, "name": name, "created_at": created, "expired": expired})
    return rows
def log(line):
    with open(os.environ["FAKE_LOG"], "a") as handle:
        handle.write(line + "\\n")
if args[:2] == ["run", "list"]:
    print(os.environ["FAKE_RUNS"])
elif args[0] == "api" and "/runs/" in " ".join(args):
    # The script asks for id, name, created_at and expired of each artifact (--jq), one per line.
    path = [a for a in args if "/runs/" in a][0]
    run = path.split("/runs/")[1].split("/")[0]
    for row in of(run):
        print(json.dumps(row))
elif args[0] == "api" and args[-1].endswith("/zip"):
    ident = args[-1].split("/")[-2]
    log("zip " + ident)
    if ident in os.environ.get("FAKE_FAIL", "").split():
        print("HTTP 503: egress", file=sys.stderr)
        sys.exit(1)
    flaky = os.path.join(os.path.dirname(os.environ["FAKE_LOG"]), "flaky-" + ident)
    if ident in os.environ.get("FAKE_FLAKY", "").split() and not os.path.exists(flaky):
        open(flaky, "w").close()
        print("HTTP 503: egress", file=sys.stderr)
        sys.exit(1)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr("id.txt", ident)
    sys.stdout.buffer.write(buf.getvalue())
else:
    sys.exit(2)
"""


class CollectScriptTest(unittest.TestCase):
    def run_script(self, runs, campaign="c1", artifacts=None, fail="", flaky=""):
        tmp = tempfile.mkdtemp()
        bin_dir = os.path.join(tmp, "bin")
        os.makedirs(bin_dir)
        gh = os.path.join(bin_dir, "gh")
        with open(gh, "w") as handle:
            handle.write(FAKE_GH)
        os.chmod(gh, 0o755)
        env = dict(os.environ)
        env.update(
            PATH=bin_dir + os.pathsep + env["PATH"],
            FAKE_RUNS=json.dumps(runs),
            FAKE_LOG=os.path.join(tmp, "log"),
            FAKE_ARTIFACTS=json.dumps(artifacts or {}),
            FAKE_FAIL=fail,
            FAKE_FLAKY=flaky,
            COLLECT_RETRY_DELAY="0",
        )
        dest = os.path.join(tmp, "artifacts")
        self.report = os.path.join(tmp, "collect.json")
        result = subprocess.run(
            [SCRIPT, campaign, dest, self.report], env=env, capture_output=True, text=True, cwd=tmp
        )
        log = []
        if os.path.exists(env["FAKE_LOG"]):
            with open(env["FAKE_LOG"]) as handle:
                log = handle.read().split("\n")[:-1]
        return result, log, dest

    def row(self, number, title, status="completed", conclusion="success", attempt=1):
        return {
            "databaseId": number,
            "displayTitle": title,
            "status": status,
            "conclusion": conclusion,
            "attempt": attempt,
        }

    def content(self, dest, run, name):
        with open(os.path.join(dest, str(run), name, "id.txt")) as handle:
            return handle.read()

    def test_downloads_the_runs_of_the_campaign_only(self):
        runs = [
            self.row(1, "campaign c1 w1"),
            self.row(2, "campaign c1 w2"),
            self.row(3, "campaign c10 w1"),
            self.row(4, "campaign other w1"),
            self.row(5, "smoke"),
        ]
        result, log, dest = self.run_script(runs)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(log), ["zip 1000", "zip 2000"])
        self.assertEqual(self.content(dest, 1, "bench-x"), "1000")

    def test_downloads_all_artifacts_of_a_run(self):
        names = [["bench-c1-w1-cell-%d" % i, False] for i in range(1, 131)] + [["custom-python", False]]
        runs = [self.row(1, "campaign c1 w1")]
        result, log, dest = self.run_script(runs, artifacts={"1": names})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(os.listdir(os.path.join(dest, "1"))), 130)
        self.assertEqual(len(log), 130)
        self.assertIn("downloaded 130 artifacts of 1 runs", result.stdout)

    def test_keeps_the_newest_artifact_of_each_name(self):
        names = [
            ["bench-a", False, 11, "2026-12-01T00:00:00Z"],
            ["bench-a", False, 12, "2026-12-02T00:00:00Z"],
            ["bench-a", False, 13, "2026-12-01T12:00:00Z"],
            ["bench-b", False, 21, "2026-12-01T00:00:00Z"],
        ]
        result, log, dest = self.run_script([self.row(1, "campaign c1 w1", attempt=3)], artifacts={"1": names})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sorted(log), ["zip 12", "zip 21"])
        self.assertEqual(self.content(dest, 1, "bench-a"), "12")
        self.assertEqual(self.content(dest, 1, "bench-b"), "21")
        self.assertIn("2 artifacts, 2 superseded duplicates dropped", result.stdout)

    def test_same_time_keeps_the_highest_id(self):
        names = [
            ["bench-a", False, 31, "2026-12-02T00:00:00Z"],
            ["bench-a", False, 30, "2026-12-02T00:00:00Z"],
        ]
        result, log, dest = self.run_script([self.row(1, "campaign c1 w1")], artifacts={"1": names})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(log, ["zip 31"])
        self.assertEqual(self.content(dest, 1, "bench-a"), "31")

    def test_writes_the_report_of_each_run(self):
        names = [
            ["bench-a", False, 11, "2026-12-01T00:00:00Z"],
            ["bench-a", False, 12, "2026-12-02T00:00:00Z"],
        ]
        runs = [
            self.row(1, "campaign c1 w1", attempt=2),
            self.row(2, "campaign c1 w2", conclusion="cancelled"),
        ]
        result, _, _ = self.run_script(runs, artifacts={"1": names})
        self.assertEqual(result.returncode, 0, result.stderr)
        with open(self.report) as handle:
            report = json.load(handle)
        self.assertEqual(
            report["runs"],
            [
                {"run_id": "1", "title": "campaign c1 w1", "attempt": 2, "conclusion": "success",
                 "bench_artifacts": 2, "unique_names": 1, "downloaded": 1, "superseded": 1},
                {"run_id": "2", "title": "campaign c1 w2", "attempt": 1, "conclusion": "cancelled",
                 "bench_artifacts": 1, "unique_names": 1, "downloaded": 1, "superseded": 0},
            ],
        )
        self.assertIn("the run 2 (campaign c1 w2) has the conclusion cancelled", result.stderr)

    def test_retries_a_failed_download(self):
        names = [["bench-a", False, 11]]
        result, log, dest = self.run_script([self.row(1, "campaign c1 w1")], artifacts={"1": names}, flaky="11")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(log, ["zip 11", "zip 11"])
        self.assertEqual(self.content(dest, 1, "bench-a"), "11")

    def test_stops_when_the_download_fails(self):
        names = [["bench-a", False, 11], ["bench-b", False, 12]]
        result, log, _ = self.run_script([self.row(1, "campaign c1 w1")], artifacts={"1": names}, fail="12")
        self.assertEqual(result.returncode, 1)
        self.assertIn("cannot download the artifact 12 (bench-b)", result.stderr)
        self.assertEqual(log.count("zip 12"), 3)

    def test_stops_when_the_newest_artifact_is_expired(self):
        names = [["bench-a", False], ["bench-b", True]]
        result, log, _ = self.run_script([self.row(1, "campaign c1 w1")], artifacts={"1": names})
        self.assertEqual(result.returncode, 1)
        self.assertIn("1 expired", result.stderr)
        self.assertEqual(log, [])

    def test_an_expired_superseded_artifact_does_not_stop(self):
        names = [
            ["bench-a", True, 11, "2026-12-01T00:00:00Z"],
            ["bench-a", False, 12, "2026-12-02T00:00:00Z"],
        ]
        result, log, _ = self.run_script([self.row(1, "campaign c1 w1")], artifacts={"1": names})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(log, ["zip 12"])

    def test_stops_when_a_run_is_not_completed(self):
        runs = [self.row(1, "campaign c1 w1"), self.row(2, "campaign c1 w2", status="in_progress")]
        result, log, _ = self.run_script(runs)
        self.assertEqual(result.returncode, 1)
        self.assertIn("in_progress", result.stderr)
        self.assertEqual(log, [])

    def test_stops_when_there_is_no_run(self):
        result, _, _ = self.run_script([self.row(5, "smoke")])
        self.assertEqual(result.returncode, 1)


def art(ident, name, created="2026-12-01T00:00:00Z", expired=False):
    return {"id": ident, "name": name, "created_at": created, "expired": expired}


class PickTest(unittest.TestCase):
    def test_ignores_other_artifacts(self):
        picked = collect.pick([art(1, "bench-a"), art(2, "custom-python")])
        self.assertEqual([a["id"] for a in picked["keep"]], [1])
        self.assertEqual(picked["bench_artifacts"], 1)

    def test_newest_wins_and_counts_the_superseded(self):
        rows = [
            art(5, "bench-a", "2026-12-02T00:00:00Z"),
            art(9, "bench-a", "2026-12-01T00:00:00Z"),
            art(3, "bench-b"),
            art(4, "bench-b"),
        ]
        picked = collect.pick(rows)
        self.assertEqual([(a["name"], a["id"]) for a in picked["keep"]], [("bench-a", 5), ("bench-b", 4)])
        self.assertEqual(picked["superseded"], 2)
        self.assertEqual(picked["unique_names"], 2)
        self.assertEqual(picked["expired"], [])

    def test_lists_expired_kept_artifacts_only(self):
        rows = [
            art(1, "bench-a", "2026-12-01T00:00:00Z", expired=True),
            art(2, "bench-a", "2026-12-02T00:00:00Z"),
            art(3, "bench-b", expired=True),
        ]
        self.assertEqual(collect.pick(rows)["expired"], ["bench-b"])


class PrBodyTest(unittest.TestCase):
    def manifest(self, runs=None, skipped=None):
        return {
            "campaign": "c1",
            "artifacts": 3,
            "samples": 40,
            "skipped": skipped or [],
            "runs": runs if runs is not None else [
                {"run_id": "1", "title": "campaign c1 w1", "attempt": 2, "conclusion": "success",
                 "bench_artifacts": 3, "unique_names": 2, "downloaded": 2, "superseded": 1},
                {"run_id": "2", "title": "campaign c1 w2", "attempt": 1, "conclusion": "cancelled",
                 "bench_artifacts": 2, "unique_names": 2, "downloaded": 2, "superseded": 0},
            ],
        }

    def test_names_the_counts_and_the_superseded_duplicates(self):
        body = collect.pr_body(self.manifest())
        self.assertIn("Results of the campaign c1.", body)
        self.assertIn("Artifacts: 3. Samples: 40.", body)
        self.assertIn("| 1 | campaign c1 w1 | 2 | success | 3 | 2 | 1 |", body)
        self.assertIn("| 2 | campaign c1 w2 | 1 | cancelled | 2 | 2 | 0 |", body)

    def test_lists_the_runs_that_are_not_success(self):
        body = collect.pr_body(self.manifest())
        self.assertIn("Runs with a conclusion that is not success:\n\n- 2 (campaign c1 w2): cancelled\n", body)

    def test_says_none_when_all_runs_are_success(self):
        body = collect.pr_body(self.manifest(runs=[]))
        self.assertIn("Runs with a conclusion that is not success: none.", body)
        self.assertIn("Skipped artifacts: none.", body)

    def test_names_the_skipped_artifacts(self):
        skipped = [{"folder": "2/bench-c1-w2-a-1", "reason": "no job.json"}]
        body = collect.pr_body(self.manifest(skipped=skipped))
        self.assertIn("Skipped artifacts:\n\n- 2/bench-c1-w2-a-1: no job.json\n", body)


if __name__ == "__main__":
    unittest.main()
