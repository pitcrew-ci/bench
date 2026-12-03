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

    def test_short_ref(self):
        bad = GOOD.replace("actions/checkout@" + SHA, "actions/checkout@v7")
        self.assertTrue(any("40-hex" in e for e in self.errors(bad)))

    def test_action_ref_differs_from_lock(self):
        bad = GOOD.replace(ACTION, "e" * 40)
        self.assertTrue(any("bench.lock.json" in e for e in self.errors(bad)))

    def test_image_outside_services_is_not_checked(self):
        text = GOOD + "  b:\n    container:\n      image: alpine:3\n"
        self.assertEqual(self.errors(text), [])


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

    def test_folder_not_in_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make(tmp, [self.cell("a", ["off"])], [("H", "a", ["off"]), ("H", "z", ["off"])])
            self.assertTrue(any("not in cells.json" in e for e in check.check_cells(tmp)))


if __name__ == "__main__":
    unittest.main()
