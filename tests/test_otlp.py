# SPDX-License-Identifier: Apache-2.0
import json
import os
import stat
import tempfile
import unittest

from bench import otlp


class OtlpTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "bench.otlp.jsonl")
        resource = {"service.name": "pitcrew-bench", "pitcrew.bench.fsync_rate": 1234.5}
        span = {
            "start_ns": 1_000_000_000,
            "end_ns": 3_500_000_000,
            "attributes": {
                "pitcrew.bench.cell": "h-sqlite",
                "pitcrew.bench.variant": "off",
                "pitcrew.bench.warmup": False,
                "pitcrew.bench.exit_code": 0,
            },
        }
        otlp.write_run(self.path, resource, span)

    def test_line_is_valid_json(self):
        with open(self.path) as handle:
            lines = handle.read().splitlines()
        self.assertEqual(len(lines), 1)
        data = json.loads(lines[0])
        span = data["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        self.assertEqual(span["name"], "pitcrew.bench.run")
        self.assertEqual(span["startTimeUnixNano"], "1000000000")
        self.assertEqual(data["resourceSpans"][0]["schemaUrl"], "https://opentelemetry.io/schemas/1.45.0")

    def test_read_runs_gives_back_values(self):
        runs = otlp.read_runs(self.path)
        self.assertEqual(len(runs), 1)
        self.assertEqual(runs[0]["cell"], "h-sqlite")
        self.assertEqual(runs[0]["variant"], "off")
        self.assertIs(runs[0]["warmup"], False)
        self.assertAlmostEqual(runs[0]["duration_s"], 2.5)
        self.assertAlmostEqual(runs[0]["fsync_rate"], 1234.5)

    def test_file_mode_is_0600(self):
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def test_second_write_appends(self):
        otlp.write_run(self.path, {}, {"start_ns": 1, "end_ns": 2, "attributes": {}})
        self.assertEqual(len(otlp.read_runs(self.path)), 2)


if __name__ == "__main__":
    unittest.main()
