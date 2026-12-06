# SPDX-License-Identifier: Apache-2.0
import json
import os
import re
import unittest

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


if __name__ == "__main__":
    unittest.main()
