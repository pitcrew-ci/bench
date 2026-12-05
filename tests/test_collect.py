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
# FAKE_ARTIFACTS maps a run id to its artifacts: [[name, expired], ...]. The default is one artifact.
artifacts = json.loads(os.environ.get("FAKE_ARTIFACTS", "{}"))
def of(run):
    return artifacts.get(run, [["bench-x", False]])
if args[:2] == ["run", "list"]:
    print(os.environ["FAKE_RUNS"])
elif args[0] == "api":
    # The script asks for the expired flag of each bench-* artifact (--jq).
    path = [a for a in args if "/runs/" in a][0]
    run = path.split("/runs/")[1].split("/")[0]
    for name, expired in of(run):
        if name.startswith("bench-"):
            print("true" if expired else "false")
elif args[:2] == ["run", "download"]:
    target = args[args.index("--dir") + 1]
    drop = int(os.environ.get("FAKE_DROP", "0"))
    names = [n for n, expired in of(args[2]) if n.startswith("bench-") and not expired]
    for name in names[: len(names) - drop]:
        os.makedirs(os.path.join(target, name), exist_ok=True)
    with open(os.environ["FAKE_LOG"], "a") as handle:
        handle.write(args[2] + "\\n")
else:
    sys.exit(2)
"""


class CollectTest(unittest.TestCase):
    def run_script(self, runs, campaign="c1", artifacts=None, drop=0):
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
            FAKE_DROP=str(drop),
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

    def test_downloads_all_artifacts_of_a_run(self):
        names = [["bench-c1-w1-cell-%d" % i, False] for i in range(1, 131)] + [["custom-python", False]]
        runs = [self.row(1, "campaign c1 w1")]
        result, _, dest = self.run_script(runs, artifacts={"1": names})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(os.listdir(os.path.join(dest, "1"))), 130)
        self.assertIn("downloaded 130 artifacts of 1 runs", result.stdout)

    def test_stops_when_the_download_is_partial(self):
        names = [["bench-a", False], ["bench-b", False], ["bench-c", False]]
        result, _, _ = self.run_script([self.row(1, "campaign c1 w1")], artifacts={"1": names}, drop=1)
        self.assertEqual(result.returncode, 1)
        self.assertIn("has 3 bench artifacts, but 2 were downloaded", result.stderr)

    def test_stops_when_an_artifact_is_expired(self):
        names = [["bench-a", False], ["bench-b", True]]
        result, log, _ = self.run_script([self.row(1, "campaign c1 w1")], artifacts={"1": names})
        self.assertEqual(result.returncode, 1)
        self.assertIn("1 expired", result.stderr)
        self.assertEqual(log, [])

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
