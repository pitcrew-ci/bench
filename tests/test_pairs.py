# SPDX-License-Identifier: Apache-2.0
import json
import os
import re
import tempfile
import unittest

from bench import check

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = {"id", "kind", "question", "source", "finding", "default_in_latest", "decision"}
DECISIONS = {"keep in pit job", "standard job has it", "drop", "pair", "not a pair"}
IDS = [
    "r-nosync", "r-stable-mtime", "r-setup-go-cache", "r-node-modules", "r-npm-env",
    "r-pip-compile", "r-garage-step", "r-health-start", "r-prepull",
    "i1-apt", "i2-postinstall", "i3-cache-pr", "i4-rust-env", "i5-threads", "i6-cancel",
    "i7-toolcache", "i8-git", "i9-compress", "i10-eslint", "i11-uv", "i12-go-flags",
    "i13-jvm", "i14-testcontainers", "i15-node-cc",
]
SOURCE = re.compile(r"@|/blob/(?:[0-9a-f]{40}|[A-Za-z0-9._/-]+)/|/releases/tag/")
BRANCHES = ("/blob/main/", "/blob/master/", "/blob/HEAD/")


class BaselineTest(unittest.TestCase):
    def load(self):
        with open(os.path.join(ROOT, "pairs", "baseline.json"), encoding="utf-8") as handle:
            return json.load(handle)

    def test_baseline_entries_complete(self):
        entries = self.load()
        for e in entries:
            self.assertEqual(set(e), KEYS, e.get("id"))
            self.assertIn(e["kind"], ("recipe", "idea"), e["id"])
            self.assertIn(e["decision"], DECISIONS, e["id"])
            self.assertIsInstance(e["default_in_latest"], bool, e["id"])
            self.assertRegex(e["source"], SOURCE, e["id"])
            for branch in BRANCHES:
                self.assertNotIn(branch, e["source"], e["id"])
            self.assertTrue(e["finding"].strip(), e["id"])
        ids = [e["id"] for e in entries]
        self.assertEqual(len(ids), len(set(ids)))
        for want in IDS:
            self.assertIn(want, ids)


SHA = "a" * 40
SHA2 = "b" * 40
TABLE = """# Upstream projects

| Cell | Project | Pin | SPDX license | Checked | State |
| --- | --- | --- | --- | --- | --- |

## Suite P

| Pair | Project | Pin | SPDX license | Checked | State |
| --- | --- | --- | --- | --- | --- |
| `go` | `o/x` | `%s` | MIT | 2026-12-06 | ready |
"""
WORKFLOW = """jobs:
  standard:
    steps:
      - uses: actions/checkout@%s
        with:
          repository: o/x
          ref: %s
  pit:
    steps:
      - uses: actions/checkout@%s
        with:
          repository: o/x
          ref: %s
"""


def make_pairs_root(tmp, sha_in_table=SHA, sha_in_workflow=SHA, license_id="MIT"):
    def put(rel, text):
        path = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)

    put("pairs/projects.json", json.dumps([{"id": "go", "stack": "Go", "repo": "o/x", "sha": SHA, "workflow": "pair-go.yml"}]))
    table = (TABLE % sha_in_table).replace("| MIT |", "| %s |" % license_id)
    put("UPSTREAMS.md", table)
    put(".github/workflows/pair-go.yml", WORKFLOW % ("c" * 40, sha_in_workflow, "c" * 40, sha_in_workflow))


class CheckPairsTest(unittest.TestCase):
    def errors(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            make_pairs_root(tmp, **kw)
            return check.check_pairs(tmp)

    def test_projects_match_upstreams(self):
        self.assertEqual(self.errors(), [])

    def test_wrong_sha_in_workflow(self):
        errors = self.errors(sha_in_workflow=SHA2)
        self.assertEqual(len(errors), 1)
        self.assertIn("pair-go.yml", errors[0])

    def test_wrong_sha_in_table(self):
        self.assertEqual(len(self.errors(sha_in_table=SHA2)), 1)

    def test_license_not_allowed(self):
        errors = self.errors(license_id="GPL-3.0-only")
        self.assertEqual(len(errors), 1)
        self.assertIn("license", errors[0])

    def test_repo_projects_file_is_valid(self):
        self.assertEqual(check.check_pairs(ROOT), [])

    def test_suite_p_section_does_not_change_cell_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            make_pairs_root(tmp)
            with open(os.path.join(tmp, "UPSTREAMS.md"), encoding="utf-8") as handle:
                self.assertEqual(check.parse_upstreams(handle.read()), {})


class PairWorkflowTest(unittest.TestCase):
    """The pair workflows of the real repository."""

    def read(self, name):
        with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as handle:
            return handle.read()

    def test_each_pair_has_two_parallel_jobs(self):
        for name in ("go", "node", "python", "jvm", "pg"):
            text = self.read("pair-%s.yml" % name)
            self.assertIn("\n  standard:\n", text)
            self.assertIn("\n  pit:\n", text)
            self.assertNotIn("needs:", text)
            self.assertEqual(text.count("runs-on: ubuntu-26.04"), 2)
            self.assertEqual(text.count("- name: Runner facts"), 2)
            self.assertEqual(text.count("pitcrew-ci/action@"), 1)

    def test_pit_job_follows_baseline(self):
        with open(os.path.join(ROOT, "pairs", "baseline.json"), encoding="utf-8") as handle:
            baseline = {e["id"]: e for e in json.load(handle)}
        # The pit job keeps these recipes only when the baseline says so.
        wanted = {
            "pair-go.yml": ("r-stable-mtime", "stable-mtime: blob"),
            "pair-node.yml": ("r-npm-env", "npm-env: quiet"),
            "pair-python.yml": ("r-pip-compile", 'PIP_COMPILE: "0"'),
            "pair-pg.yml": ("r-prepull", "prepull: postgres@sha256:"),
        }
        for name, (rid, text) in wanted.items():
            self.assertEqual(baseline[rid]["decision"], "keep in pit job", rid)
            self.assertIn(text, self.read(name))

    def test_side_by_side_chain(self):
        text = self.read("side-by-side.yml")
        self.assertIn("group: bench-campaign", text)
        self.assertIn("cancel-in-progress: false", text)
        self.assertIn("run-name: side-by-side ${{ inputs.campaign }} r${{ inputs.round }}", text)
        for name in ("go", "node", "python", "jvm", "pg"):
            self.assertIn("uses: ./.github/workflows/pair-%s.yml" % name, text)


# Project of the standard job (None: the project has no pair of its own, so the treated job is
# compared with the standard job of the same file), the names of the job-level env variables,
# the name of an extra step of the treated job, the extra flags of its command, and whether the
# jobs have a cache step.
class CheckExperimentsTest(unittest.TestCase):
    def errors(self, sha_in_workflow=SHA, license_id="MIT", workflow=True):
        with tempfile.TemporaryDirectory() as tmp:
            make_pairs_root(tmp)
            with open(os.path.join(tmp, "UPSTREAMS.md"), "a", encoding="utf-8") as handle:
                handle.write("\n## Suite P experiments\n\n| Experiment | Project | Pin | SPDX license | Checked | State |\n"
                             "| --- | --- | --- | --- | --- | --- |\n"
                             "| `i1-apt` | `o/y` | `%s` | %s | 2026-12-10 | ready |\n" % (SHA, license_id))
            if workflow:
                path = os.path.join(tmp, ".github", "workflows", "pair-x-i1-apt.yml")
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(WORKFLOW.replace("o/x", "o/y") % ("c" * 40, sha_in_workflow, "c" * 40, sha_in_workflow))
            return check.check_pairs(tmp)

    def test_valid(self):
        self.assertEqual(self.errors(), [])

    def test_wrong_sha_in_workflow(self):
        errors = self.errors(sha_in_workflow=SHA2)
        self.assertEqual(len(errors), 1)
        self.assertIn("pair-x-i1-apt.yml", errors[0])

    def test_missing_workflow(self):
        self.assertIn("does not exist", self.errors(workflow=False)[0])

    def test_license_not_allowed(self):
        self.assertIn("license", self.errors(license_id="GPL-3.0-only")[0])


EXPERIMENTS = {
    "i5-threads": ("python", ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "OMP_WAIT_POLICY"], None, None, True),
    "i12-go-flags": ("go", ["GOFLAGS"], None, None, True),
    "i13-jvm": ("jvm", ["MAVEN_ARGS"], None, None, True),
    "i15-node-cc": ("node", ["NODE_COMPILE_CACHE"], None, None, True),
    "i1-apt": (None, [], "Apt settings", None, False),
    "i2-postinstall": (None, ["CYPRESS_INSTALL_BINARY", "PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD", "PUPPETEER_SKIP_DOWNLOAD", "HUSKY"], None, None, True),
    "i4-rust-env": (None, ["CARGO_INCREMENTAL", "CARGO_PROFILE_DEV_DEBUG", "CARGO_PROFILE_DEV_SPLIT_DEBUGINFO"], None, None, True),
    "i10-eslint": (None, [], None, " --concurrency auto --cache --cache-strategy content --cache-location .eslintcache", True),
    "i3-cache-pr": (None, [], None, None, True),
    "i9-compress": (None, [], None, None, False),
    "i14-testcontainers": (None, ["TESTCONTAINERS_CHECKS_DISABLE", "TESTCONTAINERS_RYUK_DISABLED"], None, None, True),
}
# The experiment pairs of round 2.
ROUND2 = ["p1-xdist-auto", "p2-mypy-workers", "p4-pg-template", "p7-uv-python",
          "t1-tsc7", "t3-jest-v8", "t4-jest-workers", "t6-oxlint"]
# The setting of these pairs is a different action step, so they have their own tests.
SPECIAL = ("i3-cache-pr", "i9-compress")
# No upstream project: the files are made in the job.
NO_UPSTREAM = ("i9-compress",)


class ExperimentWorkflowTest(unittest.TestCase):
    """The experiment pairs pair-x-<id>.yml."""

    def read(self, name):
        with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as handle:
            return handle.read()

    def jobs(self, text):
        """Return {job name: text of the job}."""
        body = text[text.index("\njobs:\n") + 7:]
        parts = re.split(r"(?m)^  ([a-z0-9-]+):\n", body)
        return {parts[i]: parts[i + 1] for i in range(1, len(parts), 2)}

    CACHE_STEP = re.compile(r"      - uses: actions/cache@[0-9a-f]{40} # \S+\n        with:\n          path: \|\n(?:            .*\n)+          key: .*\n")

    def plain(self, job, step=None, flags=None):
        """Return a job without its cache step, its env block, its cache inputs of setup-*,
        the extra step `step` and the extra flags `flags`."""
        job = self.CACHE_STEP.sub("", job)
        if step:
            job = re.sub(r"      - name: %s\n        run: \|\n(?:          .*\n)+" % re.escape(step), "", job)
        if flags:
            self.assertIn(flags, job)
            job = job.replace(flags, "")
        job = re.sub(r"    env:\n(?:      .*\n)+", "", job)
        job = re.sub(r"(?m)^          cache(-dependency-path)?: .*\n", "", job)
        job = re.sub(r"(?m)^          (node|go|python|java)-version: .*\n", "", job)
        return re.sub(r"(?m)^  [a-z0-9-]+:\n", "  job:\n", job, count=1).rstrip()

    def test_each_experiment_is_standard_plus_one_setting(self):
        for iid, (project, env, step, flags, _) in EXPERIMENTS.items():
            if iid in SPECIAL:
                continue
            text = self.read("pair-x-%s.yml" % iid)
            jobs = self.jobs(text)
            self.assertEqual(sorted(jobs), sorted(["standard", iid]), iid)
            treated = jobs[iid]
            if project:
                base = self.jobs(self.read("pair-%s.yml" % project))["standard"]
            else:
                base = jobs["standard"]
            for name in env:
                self.assertIn("      %s:" % name, treated)
            if step:
                self.assertIn("      - name: %s\n" % step, treated)
                self.assertNotIn(step, jobs["standard"])
            if flags:
                self.assertIn(flags, treated)
                self.assertNotIn(flags, jobs["standard"])
            self.assertNotIn("    env:", jobs["standard"])
            self.assertEqual(self.plain(jobs["standard"]), self.plain(base), iid)
            self.assertEqual(self.plain(treated, step, flags), self.plain(base), iid)
            if not (env or step or flags):
                self.fail(iid + " has no setting")
            self.assertNotIn("needs:", jobs["standard"])
            self.assertNotIn("pitcrew-ci/action@", jobs[iid])

    def test_caches_have_the_side_name_and_the_salt(self):
        for iid, spec in EXPERIMENTS.items():
            if iid in SPECIAL:
                continue
            jobs = self.jobs(self.read("pair-x-%s.yml" % iid))
            for side, job in jobs.items():
                keys = re.findall(r"(?m)^          key: (.*)$", job)
                self.assertEqual(len(keys), 1 if spec[4] else 0, (iid, side))
                for key in keys:
                    self.assertIn("pair-x-%s-%s-" % (iid, side), key, (iid, side))
                    self.assertIn("${{ inputs.salt }}", key, (iid, side))
                self.assertNotIn("restore-keys", job, (iid, side))
                # The built-in cache of a setup action has no key we control.
                for value in re.findall(r"(?m)^          cache: (.*)$", job):
                    self.assertEqual(value, "false", (iid, side))
                self.assertNotIn("cache-dependency-path", job, (iid, side))
        keys = set()
        for iid, spec in EXPERIMENTS.items():
            if iid in SPECIAL:
                continue
            for job in self.jobs(self.read("pair-x-%s.yml" % iid)).values():
                keys.update(re.findall(r"(?m)^          key: (.*)$", job))
        self.assertEqual(len(keys), 2 * sum(1 for iid, spec in EXPERIMENTS.items() if spec[4] and iid not in SPECIAL))

    def test_both_sides_use_the_same_exact_tool_version(self):
        for iid in EXPERIMENTS:
            jobs = self.jobs(self.read("pair-x-%s.yml" % iid))
            versions = {side: re.findall(r"(?m)^          (?:node|go|python|java)-version: '?([^'\n]+)'?$", job)
                        for side, job in jobs.items()}
            self.assertEqual(versions["standard"], versions[iid], iid)
            for value in versions[iid]:
                self.assertRegex(value, r"^\d+\.\d+\.\d+$", iid)

    def test_experiment_upstreams_are_pinned(self):
        with open(os.path.join(ROOT, "UPSTREAMS.md"), encoding="utf-8") as handle:
            rows = check.parse_section(handle.read(), "Suite P experiments")
        self.assertEqual(sorted(rows), sorted([k for k, v in EXPERIMENTS.items() if v[0] is None and k not in NO_UPSTREAM] + ROUND2))
        self.assertEqual(check.check_experiments(ROOT), [])

    def test_experiment_apt_job_has_the_settings_file_only_on_the_treated_side(self):
        jobs = self.jobs(self.read("pair-x-i1-apt.yml"))
        for setting in ("APT::Install-Recommends", "Acquire::Languages", "path-exclude"):
            self.assertIn(setting, jobs["i1-apt"])
            self.assertNotIn(setting, jobs["standard"])
        for job in jobs.values():
            self.assertEqual(job.count("apt-get install"), 1)

    def test_experiment_actions_are_pinned_like_the_pairs(self):
        known = set()
        for name in sorted(os.listdir(os.path.join(ROOT, ".github", "workflows"))):
            if name.endswith(".yml") and not name.startswith("pair-x-"):
                known |= set(re.findall(r"uses: (\S+@[0-9a-f]{40}) # (\S+)", self.read(name)))
        for iid in EXPERIMENTS:
            text = self.read("pair-x-%s.yml" % iid)
            uses = re.findall(r"uses: (\S+)(?: # (\S+))?", text)
            self.assertTrue(uses)
            for action, tag in uses:
                self.assertIn((action, tag), known, iid)

    def test_cache_pr_pair_differs_only_in_the_save(self):
        jobs = self.jobs(self.read("pair-x-i3-cache-pr.yml"))
        self.assertEqual(sorted(jobs), ["i3-cache-pr", "standard"])
        standard, treated = jobs["standard"], jobs["i3-cache-pr"]
        self.assertRegex(standard, r"uses: actions/cache@[0-9a-f]{40} # v")
        self.assertNotIn("actions/cache/restore", standard)
        self.assertNotIn("actions/cache/save", standard)
        self.assertRegex(treated, r"uses: actions/cache/restore@[0-9a-f]{40} # v")
        self.assertNotRegex(treated, r"uses: actions/cache@")
        # The treated side saves only a seed when it restored nothing.
        self.assertEqual(len(re.findall(r"actions/cache/save@", treated)), 1)
        self.assertIn("if: steps.restore.outputs.cache-matched-key == ''", treated)
        for side, job in (("standard", standard), ("i3-cache-pr", treated)):
            keys = re.findall(r"(?m)^          key: (.*)$", job)
            self.assertIn("pair-x-i3-cache-pr-%s-" % side, keys[0])
            self.assertIn("${{ inputs.salt }}", keys[0])
            # The run id makes the exact key new in each run, so the standard side saves.
            self.assertIn("${{ github.run_id }}", keys[0])
            restore = re.findall(r"(?m)^          restore-keys: (.*)$", job)
            self.assertEqual(len(restore), 1)
            # Only the prefix of the own side: a side never restores the entry of the other side.
            self.assertEqual(restore[0], keys[0].replace("${{ github.run_id }}-${{ github.run_attempt }}", ""))
            self.assertIn("pair-x-i3-cache-pr-%s-" % side, restore[0])
        self.assertNotEqual(re.findall(r"(?m)^          key: (.*)$", standard), re.findall(r"(?m)^          key: (.*)$", treated))
        self.assertIn("            target\n", standard)
        # Same steps before the cache step.
        self.assertEqual(standard.split("      - uses: actions/cache@")[0].replace("standard:", "X:", 1),
                         treated.split("      - id: restore")[0].replace("i3-cache-pr:", "X:", 1))
        for job in (standard, treated):
            self.assertIn("run: cargo test --locked --workspace", job)

    def test_compress_pair_differs_only_in_the_level_and_the_name(self):
        jobs = self.jobs(self.read("pair-x-i9-compress.yml"))
        self.assertEqual(sorted(jobs), ["i9-compress", "standard"])
        for side, job in jobs.items():
            self.assertIn("name: pair-x-i9-compress-%s-${{ github.run_id }}-${{ github.run_attempt }}" % side, job)
            self.assertIn("retention-days: 1\n", job)
            self.assertNotIn("actions/cache", job)
        self.assertNotIn("compression-level", jobs["standard"])
        self.assertIn("          compression-level: 0\n", jobs["i9-compress"])
        def plain(side):
            job = jobs[side].replace("          compression-level: 0\n", "")
            job = re.sub(r"(?m)^  %s:$" % re.escape(side), "  job:", job)
            return job.replace("pair-x-i9-compress-%s-" % side, "pair-x-i9-compress-SIDE-").strip()
        self.assertEqual(plain("standard"), plain("i9-compress"))

    def test_experiments_are_baseline_pairs(self):
        with open(os.path.join(ROOT, "pairs", "baseline.json"), encoding="utf-8") as handle:
            baseline = {e["id"]: e for e in json.load(handle)}
        for iid in EXPERIMENTS:
            self.assertEqual(baseline[iid]["decision"], "pair", iid)

    def test_dispatcher_runs_experiments_only_when_named(self):
        text = self.read("side-by-side.yml")
        self.assertRegex(text, r"experiments:\n(?:        .*\n)*?        default: ''\n")
        jobs = self.jobs(text)
        self.assertEqual(jobs["i5-threads"].count("needs: [pg]"), 1)
        previous = "pg"
        for iid in EXPERIMENTS:
            self.assertIn("needs: [%s]" % previous, jobs[iid])
            self.assertIn("contains(format(',{0},', inputs.experiments), ',%s,')" % iid, jobs[iid])
            self.assertIn("!cancelled()", jobs[iid])
            self.assertIn("uses: ./.github/workflows/pair-x-%s.yml" % iid, jobs[iid])
            previous = iid


class Round2WorkflowTest(unittest.TestCase):
    """The experiment pairs of round 2: each has standard and treated jobs that print step_s."""

    def read(self, name):
        with open(os.path.join(ROOT, ".github", "workflows", name), encoding="utf-8") as handle:
            return handle.read()

    def jobs(self, text):
        return ExperimentWorkflowTest.jobs(self, text)

    def test_jobs_and_notices(self):
        for iid in ROUND2:
            jobs = self.jobs(self.read("pair-x-%s.yml" % iid))
            self.assertEqual(sorted(jobs), sorted(["standard", iid]), iid)
            for side, job in jobs.items():
                self.assertIn("runs-on: ubuntu-26.04", job, (iid, side))
                self.assertIn("- name: Runner facts", job, (iid, side))
                self.assertIn("title=step_s::%s/" % iid, job, (iid, side))
                self.assertIn('exit "$rc"', job, (iid, side))
                self.assertNotIn("needs:", job, (iid, side))
                keys = re.findall(r"(?m)^          key: (.*)$", job)
                self.assertEqual(len(keys), 1, (iid, side))
                self.assertIn("pair-x-%s-%s-" % (iid, side), keys[0])
                self.assertIn("${{ inputs.salt }}", keys[0])
                self.assertNotIn("restore-keys", job)

    def test_actions_are_pinned_like_the_pairs(self):
        known = set()
        for name in sorted(os.listdir(os.path.join(ROOT, ".github", "workflows"))):
            if name.endswith(".yml") and name.replace("pair-x-", "").split("-")[0] not in ("p1", "p2", "p4", "p7", "t1", "t3", "t4", "t6"):
                known |= set(re.findall(r"uses: (\S+@[0-9a-f]{40}) # (\S+)", self.read(name)))
        for iid in ROUND2:
            for action, tag in re.findall(r"uses: (\S+)(?: # (\S+))?", self.read("pair-x-%s.yml" % iid)):
                self.assertIn((action, tag), known, iid)

    def test_dispatcher_chain(self):
        jobs = self.jobs(self.read("side-by-side.yml"))
        previous = "i14-testcontainers"
        for iid in ROUND2:
            self.assertIn("needs: [%s]" % previous, jobs[iid])
            self.assertIn("contains(format(',{0},', inputs.experiments), ',%s,')" % iid, jobs[iid])
            self.assertIn("!cancelled()", jobs[iid])
            self.assertIn("uses: ./.github/workflows/pair-x-%s.yml" % iid, jobs[iid])
            previous = iid


if __name__ == "__main__":
    unittest.main()
