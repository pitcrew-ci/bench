# SPDX-License-Identifier: Apache-2.0
import random
import unittest

from bench import stats


def make_samples(cell, jobs, blocks, off_s, var_s, noise, rng, variant="pit", suite="H", per_job=None):
    """Build samples. per_job maps a job number to (off_s, var_s) to override."""
    samples = []
    for job in range(1, jobs + 1):
        o, v = (per_job or {}).get(job, (off_s, var_s))
        for block in range(1, blocks + 1):
            for half in (1, 2):
                for name, base in (("off", o), (variant, v)):
                    samples.append(
                        {
                            "campaign": "t", "window": 1, "suite": suite, "cell": cell,
                            "variant": name, "job_index": job, "job_id": "1-%d-9" % job,
                            "block": block, "half": half, "position": 1, "warmup": False,
                            "status": "ok", "exit_code": 0,
                            "duration_s": base + rng.uniform(-noise, noise),
                            "nosync_calls": 0, "fsync_rate": 100.0 * job,
                            "runner_label": "ubuntu-24.04", "pit_version": "0.1.0",
                        }
                    )
    return samples


def summary_entry(samples, cell="c", variant="pit"):
    out = stats.summarize(samples, "t", resamples=2000, seed=1)
    return next(e for e in out["cells"] if e["cell"] == cell and e["variant"] == variant)


class PercentileTest(unittest.TestCase):
    def test_known_values(self):
        data = [1, 2, 3, 4, 5]
        self.assertEqual(stats.percentile(data, 0), 1)
        self.assertEqual(stats.percentile(data, 50), 3)
        self.assertEqual(stats.percentile(data, 100), 5)
        self.assertAlmostEqual(stats.percentile(data, 25), 2.0)
        self.assertAlmostEqual(stats.percentile([10, 20], 50), 15.0)
        self.assertAlmostEqual(stats.percentile([1, 2, 3, 4], 95), 3.85)


class PairsTest(unittest.TestCase):
    def test_drops_warmup_and_failed_and_keeps_failed_count(self):
        rng = random.Random(1)
        s = make_samples("c", 2, 2, 10, 8, 0.1, rng)
        # warm-up run
        s.append(dict(s[0], warmup=True, block=0))
        # fail one variant run of job 1, block 1, half 1
        for x in s:
            if x["job_id"] == "1-1-9" and x["block"] == 1 and x["half"] == 1 and x["variant"] == "pit":
                x["status"] = "failed"
        pairs = stats.pairs(s, "c", "pit")
        self.assertEqual(len(pairs), 2 * 2 * 2 - 1)
        entry = summary_entry(s)
        self.assertEqual(entry["failed_runs"], 1)
        self.assertEqual(entry["pairs"], 7)

    def test_pair_values(self):
        rng = random.Random(1)
        s = make_samples("c", 1, 1, 10, 8, 0.0, rng)
        p = stats.pairs(s, "c", "pit")[0]
        self.assertAlmostEqual(p["saved_s"], 2.0)
        self.assertAlmostEqual(p["ratio"], 1.25)


class VerdictTest(unittest.TestCase):
    def test_gain(self):
        s = make_samples("c", 15, 2, 20, 16, 0.5, random.Random(2))
        e = summary_entry(s)
        self.assertEqual(e["verdict"], "gain")
        self.assertGreater(e["saved_s"]["ci"][0], 0)

    def test_slower(self):
        s = make_samples("c", 15, 2, 16, 20, 0.5, random.Random(2))
        self.assertEqual(summary_entry(s)["verdict"], "slower")

    def test_equal_times(self):
        s = make_samples("c", 15, 2, 20, 20, 0.5, random.Random(3))
        self.assertEqual(summary_entry(s)["verdict"], "no clear difference")

    def test_clustered_case_is_no_clear_difference(self):
        per_job = {1: (20, 10), 2: (20, 10)}
        s = []
        rng = random.Random(9)
        s += make_samples("c", 2, 20, 20, 10, 0.5, rng, per_job=per_job)
        rest = make_samples("c", 15, 1, 20, 20, 3.0, rng)
        s += [x for x in rest if x["job_index"] > 2]
        e = summary_entry(s)
        self.assertEqual(e["verdict"], "no clear difference")
        # a pair-level view of the same data would show a large median saving
        self.assertGreater(e["saved_s"]["median"], 5)

    def test_same_seed_same_interval(self):
        s = make_samples("c", 15, 2, 20, 16, 0.5, random.Random(5))
        pairs = stats.pairs(s, "c", "pit")
        a = stats.cluster_bootstrap(pairs, "saved_s", 500, 7)
        b = stats.cluster_bootstrap(pairs, "saved_s", 500, 7)
        self.assertEqual(a, b)

    def test_five_jobs_are_unstable(self):
        s = make_samples("c", 5, 2, 20, 16, 0.5, random.Random(6))
        self.assertEqual(summary_entry(s)["verdict"], "unstable")

    def test_many_failed_off_runs_are_unstable(self):
        s = make_samples("c", 15, 2, 20, 16, 0.5, random.Random(7))
        n = 0
        for x in s:
            if x["variant"] == "off" and n < 12:
                x["status"] = "failed"
                n += 1
        self.assertEqual(summary_entry(s)["verdict"], "unstable")

    def test_small_saving_is_not_a_gain(self):
        s = make_samples("c", 15, 2, 20, 19.5, 0.05, random.Random(8))
        self.assertEqual(summary_entry(s)["verdict"], "no clear difference")

    def test_check_cell_has_status_counts(self):
        s = make_samples("n", 3, 1, 1, 1, 0.0, random.Random(9), variant="nosync")
        out = stats.summarize(s, "t", kinds={"n": "check"}, resamples=100)
        self.assertTrue(all("status_counts" in e for e in out["cells"]))
        self.assertTrue(all("verdict" not in e for e in out["cells"]))

    def test_billed_minutes_for_suite_r_only(self):
        r = make_samples("c", 15, 1, 100, 50, 0.1, random.Random(10), suite="R")
        self.assertIsNotNone(summary_entry(r)["billed_minutes_changed"])
        h = make_samples("c", 15, 1, 100, 50, 0.1, random.Random(10), suite="H")
        self.assertIsNone(summary_entry(h)["billed_minutes_changed"])


if __name__ == "__main__":
    unittest.main()
