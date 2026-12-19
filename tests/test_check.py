# SPDX-License-Identifier: Apache-2.0
import json
import os
import tempfile
import unittest

from bench import check

SHA = "a" * 40
DIGEST = "sha256:" + "b" * 64
ACTION = "c" * 40


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as handle:
        handle.write(text)


def make_root(tmp, workflow):
    write(tmp, "images.lock.json", json.dumps({"pg": {"image": "postgres", "tag": "17", "digest": DIGEST}}))
    write(tmp, "bench.lock.json", json.dumps({"pit_version": "0.1.0", "action_ref": ACTION, "action_tag": "v0.1.0", "runner_label": "ubuntu-24.04"}))
    write(tmp, ".github/workflows/w.yml", workflow)


GOOD = """\
jobs:
  a:
    services:
      pg:
        image: postgres@%s
    steps:
      - uses: actions/checkout@%s # v7
      - uses: pitcrew-ci/action@%s # v0.1.0
      - uses: ./.github/actions/cell
""" % (DIGEST, SHA, ACTION)


class PinsTest(unittest.TestCase):
    def errors(self, workflow):
        with tempfile.TemporaryDirectory() as tmp:
            make_root(tmp, workflow)
            return check.check_pins(tmp)

    def test_good_file(self):
        self.assertEqual(self.errors(GOOD), [])

    def test_wrong_digest(self):
        bad = GOOD.replace("b" * 64, "d" * 64)
        self.assertTrue(any("digest" in e for e in self.errors(bad)))

    def test_missing_digest(self):
        bad = GOOD.replace("@" + DIGEST, ":17")
        self.assertTrue(any("no digest" in e for e in self.errors(bad)))

    def matrix_workflow(self, comment):
        return GOOD + """\
  b:
    services:
      db:
        image: ${{ matrix.image }}%s
""" % comment

    def errors_with_plan(self, workflow):
        with tempfile.TemporaryDirectory() as tmp:
            make_root(tmp, workflow)
            write(tmp, "experiments/keep-checks/plan.py", "")
            return check.check_pins(tmp)

    def test_matrix_image_with_pins_comment(self):
        wf = self.matrix_workflow("  # pins: experiments/keep-checks/plan.py")
        self.assertEqual(self.errors_with_plan(wf), [])

    def test_matrix_image_without_comment(self):
        self.assertTrue(any("no digest" in e for e in self.errors_with_plan(self.matrix_workflow(""))))

    def test_matrix_image_pins_path_missing(self):
        wf = self.matrix_workflow("  # pins: experiments/none.py")
        self.assertTrue(any("does not exist" in e for e in self.errors_with_plan(wf)))

    def test_other_expression_with_pins_comment(self):
        wf = self.matrix_workflow("  # pins: experiments/keep-checks/plan.py").replace(
            "${{ matrix.image }}", "${{ matrix.image }}:x")
        self.assertTrue(any("not exactly" in e for e in self.errors_with_plan(wf)))

    def test_literal_image_with_pins_comment(self):
        bad = GOOD.replace("@" + DIGEST, ":17  # pins: experiments/keep-checks/plan.py")
        self.assertTrue(any("no digest" in e for e in self.errors_with_plan(bad)))

    def test_short_ref(self):
        bad = GOOD.replace("actions/checkout@" + SHA, "actions/checkout@v7")
        self.assertTrue(any("40-hex" in e for e in self.errors(bad)))

    def test_action_ref_differs_from_lock(self):
        bad = GOOD.replace(ACTION, "e" * 40)
        self.assertTrue(any("bench.lock.json" in e for e in self.errors(bad)))

    def errors_experiment(self, workflow, name, extra):
        with tempfile.TemporaryDirectory() as tmp:
            make_root(tmp, GOOD)
            lock = {"pit_version": "0.1.0", "action_ref": ACTION, "action_tag": "v0.1.0",
                    "runner_label": "ubuntu-24.04", "experiment_actions": extra}
            write(tmp, "bench.lock.json", json.dumps(lock))
            write(tmp, ".github/workflows/%s.yml" % name, workflow)
            return check.check_pins(tmp)

    def test_experiment_action_from_lock(self):
        wf = GOOD.replace(ACTION + " # v0.1.0", "f" * 40 + " # v0.2.0")
        self.assertEqual(self.errors_experiment(wf, "experiments-x", {"v0.2.0": "f" * 40}), [])

    def test_experiment_action_wrong_ref(self):
        wf = GOOD.replace(ACTION + " # v0.1.0", "e" * 40 + " # v0.2.0")
        errors = self.errors_experiment(wf, "experiments-x", {"v0.2.0": "f" * 40})
        self.assertTrue(any("experiment_actions" in e for e in errors))

    def test_experiment_action_only_in_experiment_files(self):
        wf = GOOD.replace(ACTION + " # v0.1.0", "f" * 40 + " # v0.2.0")
        errors = self.errors_experiment(wf, "suite-x", {"v0.2.0": "f" * 40})
        self.assertTrue(any("bench.lock.json" in e for e in errors))

    def test_image_outside_services_is_not_checked(self):
        text = GOOD + "  b:\n    steps:\n      - with:\n          image: alpine:3\n"
        self.assertEqual(self.errors(text), [])

    def test_container_image_needs_a_digest(self):
        text = GOOD + "  b:\n    container:\n      image: alpine:3\n"
        self.assertTrue(any("no digest" in e for e in self.errors(text)))


class CellsTest(unittest.TestCase):
    def make(self, tmp, cells, folders):
        write(tmp, "cells/cells.json", json.dumps(cells))
        for suite, cid, variants in folders:
            write(tmp, "cells/%s/%s/cell.json" % (suite, cid), json.dumps({"id": cid, "suite": suite, "variants": [{"id": v} for v in variants]}))

    def cell(self, cid, variants, **kw):
        d = {"id": cid, "suite": "H", "variants": variants, "kind": "timed"}
        d.update(kw)
        return d

    def test_good(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make(tmp, [self.cell("a", ["off", "x"]), self.cell("p", ["none"], kind="placeholder")], [("H", "a", ["off", "x"])])
            self.assertEqual(check.check_cells(tmp), [])

    def test_missing_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make(tmp, [self.cell("a", ["off", "x"])], [])
            self.assertTrue(check.check_cells(tmp))

    def test_planned_cell_needs_no_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make(tmp, [self.cell("a", ["off", "x"], state="planned")], [])
            self.assertEqual(check.check_cells(tmp), [])

    def test_variants_differ(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make(tmp, [self.cell("a", ["off", "x"])], [("H", "a", ["off", "y"])])
            self.assertTrue(any("variants differ" in e for e in check.check_cells(tmp)))

    def test_baseline_names_a_variant_of_the_cell(self):
        with tempfile.TemporaryDirectory() as tmp:
            cell = self.cell("a", ["off", "x", "y"])
            cell["baseline"] = {"y": "x"}
            self.make(tmp, [cell], [("H", "a", ["off", "x", "y"])])
            self.assertEqual(check.check_cells(tmp), [])

    def test_baseline_with_an_unknown_variant_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            cell = self.cell("a", ["off", "x"])
            cell["baseline"] = {"x": "none"}
            self.make(tmp, [cell], [("H", "a", ["off", "x"])])
            self.assertTrue(any("baseline" in e for e in check.check_cells(tmp)))

    def test_folder_not_in_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make(tmp, [self.cell("a", ["off"])], [("H", "a", ["off"]), ("H", "z", ["off"])])
            self.assertTrue(any("not in cells.json" in e for e in check.check_cells(tmp)))


if __name__ == "__main__":
    unittest.main()


FAKE_PIT = """#!/usr/bin/env python3
import os
import sys

with open(os.environ["FAKE_PIT_LOG"], "a") as log:
    log.write(" ".join(sys.argv[1:]) + "\\n")
if sys.argv[3] != "postgres":
    sys.stderr.write('unknown preset "%s" (known: postgres, mysql)\\n' % sys.argv[3])
    sys.exit(2)
command = "" if "--no-command" in sys.argv else "    command: -c fsync=off"
print("# note")
print("services:")
print("  postgres:")
print("    image: postgres")
if command:
    print(command)
print("    env:")
print("      POSTGRES_PASSWORD: postgres")
print("    ports:")
print('      - "5432:5432"')
print('    options: --tmpfs /var/lib/postgresql:rw,size=1g --health-cmd "x"')
print("note: n")
"""

WORKFLOW = """\
jobs:
  postgres:
    services:
      postgres_preset:
        image: postgres@%s
        env:
          POSTGRES_PASSWORD: %s
        ports: ["5433:5432"]
        options: >-
          --tmpfs %s:rw,size=1g --health-cmd "x"
      postgres_command:
        image: postgres@%s
        command: -c fsync=off
        env:
          POSTGRES_PASSWORD: postgres
        options: >-
          --tmpfs /var/lib/postgresql:rw,size=1g --health-cmd "x"
"""


class PresetsTest(unittest.TestCase):
    def run_check(self, password="postgres", folder="/var/lib/postgresql"):
        import stat

        with tempfile.TemporaryDirectory() as tmp:
            pit = os.path.join(tmp, "pit")
            with open(pit, "w") as handle:
                handle.write(FAKE_PIT)
            os.chmod(pit, os.stat(pit).st_mode | stat.S_IXUSR)
            write(tmp, "images.lock.json", json.dumps({"postgres": {"image": "postgres", "tag": "19", "digest": DIGEST}}))
            self.log = os.path.join(tmp, "pit.log")
            os.environ["FAKE_PIT_LOG"] = self.log
            write(tmp, "cells/S/s-postgres/cell.json", json.dumps({"id": "s-postgres", "suite": "S", "variants": [{"id": "off"}, {"id": "preset"}, {"id": "command"}]}))
            write(tmp, ".github/workflows/suite-services.yml", WORKFLOW % (DIGEST, password, folder, DIGEST))
            errors = check.check_presets(tmp, pit)
            with open(self.log) as handle:
                self.log_text = handle.read()
            return errors

    def test_equal(self):
        self.assertEqual(self.run_check(), [])

    def test_postgres_version_comes_from_images_lock(self):
        self.run_check()
        self.assertIn("garage preset postgres --format services --version 19", self.log_text)

    def test_preset_version_none_for_other_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "images.lock.json", json.dumps({"postgres": {"image": "postgres", "tag": "19", "digest": DIGEST}}))
            self.assertIsNone(check.preset_version(tmp, "mysql"))

    def test_service_without_a_pit_preset_is_skipped(self):
        import stat

        with tempfile.TemporaryDirectory() as tmp:
            pit = os.path.join(tmp, "pit")
            with open(pit, "w") as handle:
                handle.write(FAKE_PIT)
            os.chmod(pit, os.stat(pit).st_mode | stat.S_IXUSR)
            write(tmp, "images.lock.json", "{}")
            os.environ["FAKE_PIT_LOG"] = os.path.join(tmp, "pit.log")
            write(tmp, "cells/S/s-etcd/cell.json", json.dumps({"id": "s-etcd", "suite": "S", "variants": [{"id": "off"}, {"id": "tmpfs"}, {"id": "command"}]}))
            write(tmp, ".github/workflows/suite-services.yml", "jobs: {}\n")
            self.assertEqual(check.check_presets(tmp, pit), [])

    def test_env_differs(self):
        self.assertTrue(any("env POSTGRES_PASSWORD" in e for e in self.run_check(password="other")))

    def test_tmpfs_differs(self):
        self.assertTrue(any("--tmpfs" in e for e in self.run_check(folder="/data")))


class RunnerLabelTest(unittest.TestCase):
    def errors(self, name, label):
        with tempfile.TemporaryDirectory() as tmp:
            write(tmp, "bench.lock.json", json.dumps({"runner_label": "ubuntu-26.04"}))
            write(tmp, ".github/workflows/" + name, "jobs:\n  a:\n    runs-on: %s\n" % label)
            return check.check_runner_labels(tmp)

    def test_suite_label_equal(self):
        self.assertEqual(self.errors("suite-host.yml", "ubuntu-26.04"), [])

    def test_suite_label_differs(self):
        errors = self.errors("suite-host.yml", "ubuntu-24.04")
        self.assertEqual(len(errors), 1)
        self.assertIn("differs from runner_label", errors[0])

    def test_list_form_is_checked(self):
        self.assertEqual(len(self.errors("suite-host.yml", "[ubuntu-24.04]")), 1)

    def test_pair_file_is_checked(self):
        self.assertEqual(len(self.errors("pair-go.yml", "ubuntu-24.04")), 1)

    def test_experiment_file_is_not_checked(self):
        self.assertEqual(self.errors("experiments-x.yml", "ubuntu-24.04"), [])

    def test_expression_is_not_checked(self):
        self.assertEqual(self.errors("suite-host.yml", "${{ matrix.label }}"), [])


class UpstreamsTest(unittest.TestCase):
    TABLE = (
        "| Cell | Project | Pin | SPDX license | Checked | State |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        "| `r-x` | `o/x` | `%s` | MIT | 2026-12-03 | ready |\n\n"
        "## Fallbacks\n\n| `r-x` | `o/y` | `%s` | MIT | d | s |\n"
    )

    def root(self, tmp, sha=SHA, lic="MIT", table_sha=SHA):
        write(tmp, "UPSTREAMS.md", self.TABLE % (table_sha, "d" * 40))
        spec = {"id": "r-x", "upstream": {"repo": "o/x", "sha": sha, "license": lic}}
        write(tmp, "cells/R/r-x/cell.json", json.dumps(spec))

    def test_ok(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.root(tmp)
            self.assertEqual(check.check_upstreams(tmp), [])

    def test_mismatch_license_and_short_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.root(tmp, sha="abc", lic="GPL-3.0-only", table_sha="abc")
            errors = check.check_upstreams(tmp)
            self.assertEqual(len(errors), 3)
        with tempfile.TemporaryDirectory() as tmp:
            self.root(tmp, table_sha="e" * 40)
            self.assertIn("differs", check.check_upstreams(tmp)[0])
