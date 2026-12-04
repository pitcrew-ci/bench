# X5: re-run of the MAYBE Python items

This experiment measures three items again with more samples. All numbers come from
bench run 47411288599 (3 jobs for each item, runner label ubuntu-24.04, one architecture: x86_64).
No arm64 runner is in this run. The result for arm64 is not measured.

## Method

- Each job runs rounds. In a round, the variants run one after the other in the same job.
- A job stops when the next round does not fit in the round budget (1500 s). Because of this, n differs between jobs.
- The pooled median uses all samples of all 3 jobs.
- The gain is the median of the 3 job gains. Each job gain compares the job median of the variant with the job median of "off" in the same job.
- IQR is the interquartile range of the pooled samples (Q1 to Q3).
- The 3 jobs of one item can run on different CPU types. This widens the pooled IQR. The job gains are the better measure.
- Rule: a change inside the run-to-run spread is not SHIP.

## Results

All values are in seconds. Run id for all rows: 47411288599. Arch: x86_64.

| Item | Off: median (IQR), n | Variant: median (IQR), n | Gain (job gains) | Verdict |
| --- | --- | --- | --- | --- |
| py312 line coverage, sys.monitoring core | 54.4 (53.4 to 56.9), 45 | 20.9 (20.2 to 21.7), 45 | -62.5 % (-61, -63, -63) | SHIP |
| py313 line coverage, sys.monitoring core | 85.8 (51.0 to 87.7), 36 | 34.1 (20.2 to 34.9), 36 | -60.2 % (-60, -60, -60) | SHIP |
| py313 branch coverage, sys.monitoring core | 55.8 (55.2 to 56.3), 45 | not supported, 0 | none | NO |
| black tests, python-build-standalone | 18.9 (18.7 to 22.8), 40 | 16.0 (15.7 to 18.1), 40 | -15.9 % (-16, -16, -30) | MAYBE |
| black tests, Ubuntu Python | 18.9 (18.7 to 22.8), 40 | 17.2 (16.7 to 19.7), 40 | -10.6 % (-11, -10, -20) | MAYBE |
| mypy, python-build-standalone | 13.5 (13.4 to 15.9), 40 | 11.7 (11.6 to 13.1), 40 | -13.5 % (-13, -13, -25) | MAYBE |
| mypy, Ubuntu Python | 13.5 (13.4 to 15.9), 40 | 12.3 (12.3 to 14.0), 40 | -8.8 % (-9, -9, -16) | MAYBE |
| wagtail install, PIP_COMPILE=0 | 21.8 (21.0 to 24.4), 25 | 15.6 (14.8 to 15.8), 25 | -30.1 % (-30, -29, -31) | SHIP |
| wagtail first import, PIP_COMPILE=0 | 2.0 (2.0 to 2.9), 25 | 3.2 (3.1 to 3.3), 25 | +57.2 % (+57, +59, +52) | cost |
| wagtail tests, PIP_COMPILE=0 | 48.9 (48.3 to 49.6), 25 | 49.5 (48.3 to 50.1), 25 | +0.4 % (+0, +1, -2) | no change |
| wagtail total, PIP_COMPILE=0 | 75.1 (73.4 to 77.5), 25 | 70.2 (68.1 to 70.9), 25 | -7.5 % (-7, -7, -9) | SHIP |
| tc total, PIP_COMPILE=0 | 5.2 (5.1 to 7.0), 45 | 4.4 (4.4 to 5.9), 45 | -14.7 % (-14, -15, -15) | SHIP |

n per job: py313 line coverage 10, 15, 11. black and mypy 15, 15, 10. wagtail 10, 9, 6.
All other items 15, 15, 15.

## Notes

- sys.monitoring, py312 and py313 line coverage: the line totals match the default core
  (py312: 9337 of 10189 lines in both runs).
- sys.monitoring, py313 branch coverage: coverage 7.18 cannot measure branches with sys.monitoring on Python 3.13.
  It warns, and the project turns warnings into errors. All 45 sysmon runs failed. NO.
- python-build-standalone: the download, check, and unpack step takes 1.9 s (IQR 1.9 to 2.1, n = 9).
  The gain on one black run is about 2.9 s. The net gain is about 1 s for one test run in a job.
  The gain is outside the spread in each job. The verdict is MAYBE because the net gain is small.
  This build has 5 BOLT sections. The setup-python build and the Ubuntu build have 0.
- The gain on the third runner (a different CPU type) is larger than on the other two.
  This is why the job gains differ.
- Ubuntu Python: this run does not measure the install time of the Ubuntu package. The verdict is MAYBE.
- PIP_COMPILE=0: the install is faster, and the first import is slower. The test time does not change.
  The total, which includes the first import and the tests, is lower in all 3 jobs.
  The .pyc count after the wagtail install is 5902 (off) and 411 (nocompile).

## Limits

- One architecture (x86_64). Arm64 is not measured.
- The runner CPU type differs between jobs: AMD and Intel types, two vendors.
- Each item uses one project (black for the interpreter and coverage items, wagtail and tc for pip).
  Other projects can give other numbers.
- The runs measure wall time on shared runners. The jobs run 3 at a time.
