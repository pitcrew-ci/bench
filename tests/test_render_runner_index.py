# SPDX-License-Identifier: Apache-2.0
import unittest

from bench import render


def host(hid, model, share, jobs, metrics=True):
    return {
        "id": hid,
        "cpu": {"model": model, "vendor": "AuthenticAMD", "count": 4},
        "memory_gib": 15,
        "disks": [{"driver": "nvme", "model": "Disk A", "size_mb": 10}, {"driver": "unknown", "model": "unknown", "size_mb": 0}],
        "root_fs": {"fstype": "ext4"},
        "hypervisor": "KVM",
        "dmi": {"sys_vendor": "Vendor X", "product_name": "Product Y"},
        "seen": {"jobs": jobs, "share": share, "date_first": "2026-12-04", "date_last": "2026-12-10"},
        "metrics": {"fsync_rate": {"unit": "calls/s", "n": jobs, "p50": 6000.0, "p95": 6300.0}} if metrics else {},
    }


INDEX = {
    "schema": "pitcrew.runner-index/v1",
    "generated_at": "2026-12-11T21:07:01Z",
    "sources": [
        {"date_first": "2026-12-04", "date_last": "2026-12-04"},
        {"date_first": "2026-12-05", "date_last": "2026-12-05"},
    ],
    "labels": [{
        "runner_label": "lab-1", "jobs": 10, "date_first": "2026-12-04", "date_last": "2026-12-05",
        "host_types": [host("lab-1/a", "CPU A", 0.7, 7), host("lab-1/b", "CPU B", 0.3, 3, metrics=False)],
        "comparisons": [{"metric": "fsync_rate", "base": "lab-1/a", "other": "lab-1/b", "ratio_p50": 0.5, "ci95": [0.4, 0.6], "verdict": "slower"}],
    }],
    "macos": {"note": "", "labels": []},
    "coverage": [{"runner_label": "lab-1", "jobs_expected": 12, "jobs_received": 10, "jobs_missing": 2}],
}


class RunnerIndexTest(unittest.TestCase):
    def setUp(self):
        self.page = render.render_runner_index(INDEX)

    def test_front_matter_and_status_line(self):
        self.assertIn('title: "Runner index"', self.page)
        self.assertIn(render.BANNER, self.page)
        self.assertIn("Census data from 2026-12-04 to 2026-12-05, 2 census days, generated on 2026-12-11.", self.page)
        self.assertIn("The data comes from GitHub-hosted runners. It changes from day to day.", self.page)

    def test_two_host_types_with_share(self):
        self.assertIn("### Host type a", self.page)
        self.assertIn("### Host type b", self.page)
        self.assertIn("| Jobs | 7 (70.0 %) |", self.page)
        self.assertIn("| CPU model | CPU B |", self.page)
        self.assertIn("| Disk | Disk A (nvme) |", self.page)
        self.assertIn("| DMI vendor and product | Vendor X Product Y |", self.page)
        self.assertIn("p50 6000.0, p95 6300.0 calls/s, n=7", self.page)

    def test_missing_metric_says_not_measured(self):
        self.assertIn("| fsync rate (calls/s) | Not measured |", self.page)

    def test_comparison_and_coverage(self):
        self.assertIn("| a | b | fsync_rate | 0.500 | 0.400 to 0.600 | slower |", self.page)
        self.assertIn("| lab-1 | 12 | 10 | 2 |", self.page)

    def test_no_index(self):
        page = render.render_runner_index(None)
        self.assertIn("Not measured", page)

    def test_null_ratio(self):
        idx = {**INDEX, "labels": [{**INDEX["labels"][0], "comparisons": [{"metric": "fsync_rate", "base": "lab-1/a", "other": "lab-1/b", "ratio_p50": None, "ci95": None, "verdict": "not measured"}]}]}
        self.assertIn("| a | b | fsync_rate | Not measured | Not measured | not measured |", render.render_runner_index(idx))


if __name__ == "__main__":
    unittest.main()
