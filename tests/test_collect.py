# SPDX-License-Identifier: Apache-2.0
import json
import os
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "collect.sh")

FAKE_GH = """#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
if args[:2] == ["run", "list"]:
    print(os.environ["FAKE_RUNS"])
elif args[:2] == ["run", "download"]:
    target = args[args.index("--dir") + 1]
    os.makedirs(os.path.join(target, "bench-x"), exist_ok=True)
    with open(os.environ["FAKE_LOG"], "a") as handle:
        handle.write(args[2] + "\\n")
else:
    sys.exit(2)
"""


class CollectTest(unittest.TestCase):
    def run_script(self, runs, campaign="c1"):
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
        )
        dest = os.path.join(tmp, "artifacts")
        result = subprocess.run([SCRIPT, campaign, dest], env=env, capture_output=True, text=True)
        log = []
        if os.path.exists(env["FAKE_LOG"]):
            with open(env["FAKE_LOG"]) as handle:
                log = handle.read().split()
        return result, log, dest

    def row(self, number, title, status="completed"):
        return {"databaseId": number, "displayTitle": title, "status": status, "conclusion": "success"}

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
        self.assertEqual(sorted(log), ["1", "2"])
        self.assertTrue(os.path.isdir(os.path.join(dest, "1", "bench-x")))

    def test_stops_when_a_run_is_not_completed(self):
        runs = [self.row(1, "campaign c1 w1"), self.row(2, "campaign c1 w2", status="in_progress")]
        result, log, _ = self.run_script(runs)
        self.assertEqual(result.returncode, 1)
        self.assertIn("in_progress", result.stderr)
        self.assertEqual(log, [])

    def test_stops_when_there_is_no_run(self):
        result, _, _ = self.run_script([self.row(5, "smoke")])
        self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()
