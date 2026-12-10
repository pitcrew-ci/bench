# SPDX-License-Identifier: Apache-2.0
import json
import os
import subprocess
import tempfile
import unittest

from bench import sidebyside as sbs

HERE = os.path.dirname(os.path.abspath(__file__))
FIX = os.path.join(HERE, "fixtures", "side-by-side")
LOCK = {"runner_label": "ubuntu-26.04", "pit_version": "0.4.4", "action_tag": "v0.4.5"}


def fixture(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as handle:
        return json.load(handle)


def fake_gh(path, key):
    if "/workflows/" in path:
        return fixture("runs.json")
    if "/runs/101/jobs" in path:
        return fixture("jobs-101.json")
    if "/runs/102/jobs" in path:
        return fixture("jobs-102.json")
    if path.endswith("/check-runs/1001/annotations"):
        return fixture("annotations-1001.json")
    return []


def run_of(number):
    return next(r for r in fixture("runs.json") if r["id"] == number)


def row(run_id, side, wall, attempt=1, conclusion="success", cpu="A", project="go", queue=5.0):
    return {
        "run_id": str(run_id), "run_attempt": attempt, "round": 1, "job_id": run_id * 10 + (side == "pit"),
        "project": project, "side": side, "conclusion": conclusion,
        "created_at": "", "started_at": "", "completed_at": "",
        "wall_s": float(wall), "queue_s": queue, "steps": [{"name": "t", "conclusion": "success", "seconds": wall / 2.0}],
        "cpu": cpu, "image": "i",
    }


def rows_for(standard, treated, side="pit", **kw):
    rows = []
    for i, (a, b) in enumerate(zip(standard, treated), start=1):
        rows.append(row(i, "standard", a, **kw))
        rows.append(row(i, side, b, **kw))
    return rows


class SelectTest(unittest.TestCase):
    def test_select_runs_by_title(self):
        selected, skipped = sbs.select_runs(fixture("runs.json"), "c1")
        self.assertEqual([r["id"] for r in selected], [101, 102])
        self.assertEqual([(s["round"], s["reason"]) for s in skipped], [(3, "not completed")])
        ids = {r["id"] for r in selected} | {int(s["run_id"]) for s in skipped}
        for absent in (104, 105, 106):
            self.assertNotIn(absent, ids)

    def test_parse_annotation(self):
        got = sbs.parse_annotation("cpu=AMD EPYC 7763 64-Core Processor; image=20261122.9.1")
        self.assertEqual(got, {"cpu": "AMD EPYC 7763 64-Core Processor", "image": "20261122.9.1"})
        self.assertEqual(sbs.parse_annotation("other"), {})


class JobsTest(unittest.TestCase):
    def parse(self, number, notes=None):
        return sbs.parse_jobs(fixture("jobs-%d.json" % number), run_of(number), notes or {})

    def test_parse_jobs_wall_and_queue(self):
        rows, skipped = self.parse(101)
        by = {(r["project"], r["side"]): r for r in rows}
        self.assertEqual(len(rows), 2)
        self.assertEqual(skipped, [])
        self.assertEqual(by[("go", "standard")]["wall_s"], 180.0)
        self.assertEqual(by[("go", "standard")]["queue_s"], 5.0)
        self.assertEqual(by[("go", "pit")]["wall_s"], 100.0)
        self.assertNotIn("plan", {r["project"] for r in rows})

    def test_parse_jobs_steps(self):
        rows, _ = self.parse(101)
        std = next(r for r in rows if r["side"] == "standard")
        self.assertEqual([s["seconds"] for s in std["steps"]], [2.0, 0.0, 160.0])
        self.assertEqual(std["steps"][2]["name"], "Run go test")

    def test_job_without_completed_at_is_skipped(self):
        jobs = fixture("jobs-101.json")
        jobs[1]["completed_at"] = None
        jobs[1]["conclusion"] = None
        rows, skipped = sbs.parse_jobs(jobs, run_of(101), {})
        self.assertEqual([r["side"] for r in rows], ["pit"])
        self.assertEqual(skipped, [{"run_id": "101", "reason": "job not completed", "job": "go / standard"}])

    def test_attempts_differ_not_paired(self):
        rows, _ = self.parse(102)
        data = sbs.pair_rows(rows)["go"]
        self.assertEqual(data["pairs"], [])
        self.assertEqual(data["skipped"], [{"run_id": "102", "reason": "attempts differ"}])

    def test_failed_job_counted(self):
        rows = rows_for([100, 101], [60, 61])
        rows[1]["conclusion"] = "failure"
        data = sbs.pair_rows(rows)["go"]
        self.assertEqual(data["failed"], {"standard": 0, "treated": 1})
        self.assertEqual([p["run_id"] for p in data["pairs"]], ["2"])

    def test_cpu_mismatch_counted(self):
        rows = rows_for([100], [60])
        rows[0]["cpu"] = "A"
        rows[1]["cpu"] = "B"
        summary = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="t")
        entry = summary["projects"][0]
        self.assertEqual(entry["cpu_mismatch"], 1)
        self.assertEqual(entry["n"], 1)


class TreatedSideTest(unittest.TestCase):
    """An experiment pair has the treated side named by the idea id, not pit."""

    def test_treated_side_other_than_pit(self):
        rows = rows_for(range(100, 110), range(60, 70), side="i12-go-flags", project="i12-go-flags")
        e = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="t", resamples=200)["projects"][0]
        self.assertEqual(e["project"], "i12-go-flags")
        self.assertEqual(e["treated_side"], "i12-go-flags")
        self.assertEqual(e["n"], 10)
        self.assertEqual(e["delta"]["median_s"], -40.0)
        self.assertEqual(e["verdict"], "gain")

    def test_treated_side_failure_is_counted(self):
        rows = rows_for([100, 101], [60, 61], side="i5-threads", project="i5-threads")
        rows[1]["conclusion"] = "failure"
        data = sbs.pair_rows(rows)["i5-threads"]
        self.assertEqual(data["treated"], "i5-threads")
        self.assertEqual(data["failed"], {"standard": 0, "treated": 1})
        self.assertEqual([p["run_id"] for p in data["pairs"]], ["2"])

    def test_job_name_of_a_called_pair(self):
        jobs = fixture("jobs-101.json")
        jobs[2]["name"] = "i13-jvm / i13-jvm"
        jobs[1]["name"] = "i13-jvm / standard"
        rows, _ = sbs.parse_jobs(jobs, run_of(101), {})
        self.assertEqual({(r["project"], r["side"]) for r in rows}, {("i13-jvm", "standard"), ("i13-jvm", "i13-jvm")})

    def test_notes_name_the_treated_side(self):
        rows = rows_for([100], [60], side="i15-node-cc", project="i15-node-cc")
        e = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="t", resamples=50)["projects"][0]
        self.assertIn("failed: standard 0, i15-node-cc 0;", sbs._notes(e))


class FixRoundTest(unittest.TestCase):
    def test_rerun_counts_as_failed(self):
        rows = rows_for([100, 101], [60, 61])
        rows[0]["run_attempt"] = 2
        rows[1]["run_attempt"] = 2
        data = sbs.pair_rows(rows)["go"]
        self.assertEqual(data["failed"], {"standard": 1, "treated": 1})
        self.assertEqual([p["run_id"] for p in data["pairs"]], ["2"])
        self.assertIn({"run_id": "1", "reason": "re-run (attempt 2)"}, data["skipped"])

    def test_unknown_cpu_is_counted_apart(self):
        rows = rows_for([100], [60])
        rows[1]["cpu"] = ""
        e = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="t", resamples=50)["projects"][0]
        self.assertEqual((e["cpu_mismatch"], e["cpu_unknown"]), (0, 1))

    def test_same_cpu_result_needs_five_pairs(self):
        rows = rows_for(range(100, 108), range(60, 68))
        rows[0]["cpu"] = "B"
        e = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="t", resamples=50)["projects"][0]
        self.assertEqual(e["cpu_mismatch"], 1)
        self.assertEqual(e["same_cpu"]["n"], 7)
        rows = rows_for(range(100, 104), range(60, 64))
        e = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="t", resamples=50)["projects"][0]
        self.assertIsNone(e["same_cpu"])

    def test_table_shows_notes_and_same_cpu_row(self):
        rows = rows_for(range(100, 108), range(60, 68))
        rows[0]["cpu"] = "B"
        summary = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="2026-12-10T00:00:00Z", resamples=50)
        text = sbs.render_table(summary, PROJECTS)
        self.assertIn("cpu mismatch: 1", text)
        self.assertIn("| go (same cpu only) |", text)

    def test_newest_run_of_a_round_wins(self):
        runs = fixture("runs.json")
        newer = dict(runs[0], id=201)
        selected, skipped = sbs.select_runs(runs + [newer], "c1")
        self.assertEqual([r["id"] for r in selected], [201, 102])
        self.assertTrue(any(s["run_id"] == "101" and "older" in s["reason"] for s in skipped))

    def test_other_branch_or_event_is_ignored(self):
        runs = [dict(r) for r in fixture("runs.json")]
        runs[0]["head_branch"] = "x"
        runs[1]["event"] = "push"
        self.assertEqual(sbs.select_runs(runs, "c1")[0], [])

    def test_skipped_step_is_not_zero(self):
        rows = rows_for([100], [60])
        for r in rows:
            r["steps"] = [{"name": "s", "conclusion": "skipped", "seconds": None}]
        e = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="t", resamples=50)["projects"][0]
        self.assertEqual(e["steps"]["standard"], {"s": "skipped"})

    def test_skipped_job_has_name(self):
        jobs = fixture("jobs-101.json")
        jobs[1]["completed_at"] = None
        _, skipped = sbs.parse_jobs(jobs, run_of(101), {})
        self.assertEqual(skipped[0]["job"], "go / standard")


class SummaryTest(unittest.TestCase):
    def summary(self, standard, treated):
        return sbs.summarize(rows_for(standard, treated), "c1", LOCK, [run_of(101)], [], now="t", resamples=500)

    def test_summary_gain(self):
        s = self.summary(range(100, 110), range(60, 70))
        e = s["projects"][0]
        self.assertEqual(s["schema"], sbs.SCHEMA)
        self.assertEqual(e["n"], 10)
        self.assertEqual(e["delta"]["median_s"], -40.0)
        self.assertEqual(e["delta"]["ci"], [-40.0, -40.0])
        self.assertEqual(e["delta"]["share"], -0.383)
        self.assertEqual(e["verdict"], "gain")
        self.assertEqual(e["treated_side"], "pit")
        self.assertEqual(e["standard"]["median_s"], 104.5)
        self.assertEqual(e["steps"]["standard"], {"t": 52.25})

    def test_summary_unstable_below_min_jobs(self):
        s = self.summary([100, 101, 102], [60, 61, 62])
        self.assertEqual(s["projects"][0]["verdict"], "unstable")

    def test_summary_no_clear_difference(self):
        s = self.summary([100] * 10, [100] * 10)
        e = s["projects"][0]
        self.assertEqual(e["verdict"], "no clear difference")
        self.assertEqual(e["delta"]["median_s"], 0.0)
        self.assertEqual(str(e["delta"]["median_s"]), "0.0")

    def test_summary_unstable_when_many_fail(self):
        rows = rows_for(range(100, 110), range(60, 70))
        for r in rows[:6]:
            if r["side"] == "pit":
                r["conclusion"] = "failure"
        s = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="t", resamples=200)
        self.assertEqual(s["projects"][0]["verdict"], "unstable")


PROJECTS = [
    {"id": "go", "repo": "go-gorm/gorm"},
    {"id": "node", "repo": "nestjs/nest"},
]


class RenderTableTest(unittest.TestCase):
    def test_render_table_rows(self):
        rows = rows_for(range(100, 110), range(60, 70))
        summary = sbs.summarize(rows, "c1", LOCK, [run_of(101)], [], now="2026-12-10T10:00:00Z", resamples=200)
        text = sbs.render_table(summary, PROJECTS)
        line = next(l for l in text.splitlines() if l.startswith("| go | go-gorm/gorm |"))
        self.assertIn("-40.00 [-40.00, -40.00]", line)
        self.assertIn("gain", line)
        self.assertIn("measured on GitHub-hosted runners", text)
        self.assertIn("(campaign c1, 2026-12-10, pit 0.4.4, runner ubuntu-26.04)", text)
        node = next(l for l in text.splitlines() if l.startswith("| node |"))
        self.assertIn("Not measured", node)
        for table_line in [l for l in text.splitlines() if l.startswith("|")]:
            self.assertEqual(table_line.count("|"), 11, table_line)

    def test_render_table_not_measured(self):
        text = sbs.render_table(None, PROJECTS)
        self.assertIn("Not measured", text)
        self.assertIn("| Project | Repository | Standard median (s) | pit median (s) | Change (s) [95 % CI] | Change (%) | Verdict | n | Run ids |", text)


class CollectTest(unittest.TestCase):
    def test_collect_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = sbs.collect("c1", tmp, gh=fake_gh, lock=LOCK)
            with open(os.path.join(tmp, "side-by-side.json"), encoding="utf-8") as handle:
                data = json.load(handle)
            self.assertEqual(data["schema"], sbs.SCHEMA)
            self.assertEqual([p["project"] for p in data["projects"]], ["go"])
            self.assertEqual(data["projects"][0]["run_ids"], ["101"])
            self.assertEqual(data["runner_label"], "ubuntu-26.04")
            self.assertEqual(data, json.loads(json.dumps(summary)))
            with open(os.path.join(tmp, "side-by-side-jobs.json"), encoding="utf-8") as handle:
                jobs = json.load(handle)
            self.assertEqual(len(jobs), 4)
            std = next(j for j in jobs if j["job_id"] == 1001)
            self.assertEqual(std["cpu"], "AMD EPYC 7763 64-Core Processor")
            self.assertTrue(any(s["reason"] == "not completed" for s in data["skipped"]))
            self.assertTrue(any("attempts differ" in s["reason"] for s in data["skipped"]))

    def test_collect_no_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "out")
            self.assertIsNone(sbs.collect("c9", out, gh=fake_gh, lock=LOCK))
            self.assertEqual(os.listdir(tmp), [])

    def test_collect_missing_workflow_is_no_run(self):
        def missing(path, key):
            raise subprocess.CalledProcessError(1, "gh", stderr="gh: Not Found (HTTP 404)")

        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(sbs.collect("c1", tmp, gh=missing, lock=LOCK))
            self.assertEqual(os.listdir(tmp), [])


class RecordedSmokeTest(unittest.TestCase):
    """The jobs of round 1 of the campaign smoke-u26 (run 47663332586), as recorded."""

    def test_recorded_smoke_run(self):
        smoke = os.path.join(FIX, "smoke")
        with open(os.path.join(smoke, "jobs.json"), encoding="utf-8") as handle:
            jobs = json.load(handle)
        run = {"id": 47663332586, "display_title": "side-by-side smoke-u26 r1", "run_attempt": 1}
        notes = {}
        for job in jobs:
            with open(os.path.join(smoke, "annotations-%d.json" % job["id"]), encoding="utf-8") as handle:
                for item in json.load(handle):
                    if item.get("title") == "runner":
                        notes[job["id"]] = sbs.parse_annotation(item["message"])
        rows, skipped = sbs.parse_jobs(jobs, run, notes)
        self.assertEqual(skipped, [])
        self.assertEqual(len(rows), 10)
        self.assertEqual({r["project"] for r in rows}, {"go", "node", "python", "jvm", "pg"})
        self.assertEqual({r["side"] for r in rows}, {"standard", "pit"})
        for r in rows:
            self.assertGreater(r["wall_s"], 0)
            self.assertTrue(r["cpu"])
        self.assertEqual(len(sbs.pair_rows(rows)), 5)


if __name__ == "__main__":
    unittest.main()
