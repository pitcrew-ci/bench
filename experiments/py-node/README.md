# Python and Node experiments (X3a)

These experiments measure changes that can make Python and Node CI jobs faster.
They measure only. A change becomes a pit feature only when it gives a gain of 10 % or
more on a realistic workload and is safe on a runner that is used for one job only.

Start the workflow `experiments-py-node.yml` by hand. Each job runs the variants in turns
(off, variant, off, variant ... and in reverse order on even rounds), 5 rounds for each
job, 3 jobs for each experiment. The workflow runs at most 3 jobs at the same time.

Full run: 47319790401. The runner was ubuntu-24.04 (4 vCPU, 16 GB, image
ubuntu24-20261129.29.1, Node 22.23.5, npm 10.9.9, Python 3.12.16, uv 0.13.12, ccache 4.9.1).
The hosts were mixed (AMD EPYC and Intel Xeon; Azure kernel 7.0.0-1020 and AWS kernel
7.0.0-1018). The speed differs between hosts, so each gain is the median of the 3 job
gains. Each job compares its own variant and its own off runs.

All workloads are public projects pinned to a tag or a commit: black 258e7dbf, mypy
ad02a35e (v2.4.1), SQLAlchemy 3aeaa68b, wagtail bf14d6cb, and the NestJS and TypeORM
repositories (see the notes in each result file).

## Results

Gain is the change of the median time against off. A minus sign means faster. n is the
number of runs for each job (5 means 3 jobs with 5 runs). Run ID is 47319790401 for all rows.

| Experiment and variant | Median off | Median variant | Gain | n | Verdict |
|---|---|---|---|---|---|
| x-npm-env: quiet (audit, fund, update notifier, progress off), npm ci, warm cache, helmet | 8.4 s | 7.4 s | -13 % | 5,5,5 | KEEP |
| x-npm-env: quiet, npm ci, warm cache, nest | 11.8 s | 11.1 s | -8 %, -38 %, -37 % | 5,5,5 | KEEP |
| x-npm-env: quiet, npm ci, empty cache, helmet | 37.6 s | 8.2 s | -80 % | 5,5,5 | KEEP |
| x-npm-env: offline (quiet and prefer-offline) | | | same as quiet | 5,5,5 | NO (no extra gain) |
| x-pip-nocompile: PIP_COMPILE=0, wagtail install | 24.2 s | 16.7 s | -30 % | 5,5,5 | MAYBE |
| x-pip-nocompile: PIP_COMPILE=0, wagtail install and tests | 70.7 s | 65.2 s | -8 % | 5,5,5 | MAYBE |
| x-pip-nocompile: PIP_COMPILE=0, requirements of d-tc-python, install and import | 5.2 s | 4.3 s | -17 % | 5,5,5 | MAYBE |
| x-pip-nocompile: uv pip install, wagtail install | 24.2 s | 3.1 s | -87 % | 5,5,5 | KEEP |
| x-pip-nocompile: uv pip install, wagtail install and tests | 70.7 s | 52.5 s | -27 % | 5,5,5 | KEEP |
| x-pip-nocompile: uv pip install, requirements of d-tc-python | 5.2 s | 1.1 s | -80 % | 5,5,5 | KEEP |
| x-pip-nocompile: uv pip install --compile-bytecode, wagtail install and tests | 70.7 s | 53.2 s | -25 % | 5,5,5 | KEEP (not better than uv alone) |
| x-node-cache-shape: nm (cache node_modules, no npm ci) against ~/.npm and npm ci | 14.5 s | 3.7 s | -77 % | 5,5,5 | KEEP |
| x-node-cache-shape: nm-tmpfs (node_modules on a tmpfs) | 14.5 s | 2.8 s | -81 % | 5,5,5 | NO (only 4 points more than nm; uses RAM) |
| x-node-compile-cache: warm, nest build, test and lint pipeline | 63.0 s | 59.6 s | -4 % | 5,5,5 | NO |
| x-node-compile-cache: cold | 63.0 s | 60.4 s | -3 % | 5,5,5 | NO |
| x-node-semispace: 64 MiB or 128 MiB, nest build, nest test, typeorm tsc and lint | | | -5 % to +9 %, memory +9 % to +41 % | 5,5,5 | NO |
| x-native-jobs: parallel jobs, classic-level (node-gyp) | 14.2 s | 6.8 s | -52 % | 5,5,5 | MAYBE |
| x-native-jobs: parallel jobs, sqlite3 (node-gyp) | 65.2 s | 61.6 s | -6 % | 5,5,5 | NO |
| x-native-jobs: parallel jobs, lxml (pip, setuptools) | 124.9 s | 125.1 s | 0 % | 5,5,5 | NO |
| x-native-jobs: jobs and warm ccache, classic-level, sqlite3, lxml | 14.2 s, 65.2 s, 124.9 s | 1.0 s, 1.2 s, 6.0 s | -93 %, -98 %, -95 % | 5,5,5 | MAYBE (upper bound) |
| x-py-cov-sysmon: coverage 7.18 on Python 3.12, line coverage, sysmon against the default core | 84.8 s | 30.5 s | -64 % | 5,4,4 | MAYBE |
| x-py-cov-sysmon: coverage 7.18 on Python 3.12, branch coverage, sysmon | 94.3 s | not measured | not measured | 0 | MAYBE (not supported, see limits) |
| x-py-cov-sysmon: Python 3.14, default core (sysmon) against COVERAGE_CORE=ctrace | 32.0 s | 89.2 s (ctrace) | default is 64 % faster | 5,3,4 | KEEP (use 3.14, no setting needed) |
| x-py-cov-sysmon: larger GC threshold on top of sysmon | 30.5 s | 29.3 s | -1 % to -4 % | 5,4,4 | NO |
| x-py-interpreter-bolt: python-build-standalone x86_64 (PGO, LTO, BOLT) against setup-python, black tests | 19.3 s | 16.0 s | -19 % | 5,5,5 | MAYBE |
| x-py-interpreter-bolt: python-build-standalone x86_64, mypy self-check | 13.6 s | 11.7 s | -14 % | 5,5,5 | MAYBE |
| x-py-interpreter-bolt: python-build-standalone x86_64_v3, black tests, mypy | 19.3 s, 13.6 s | 17.1 s, 12.2 s | -11 %, -11 % | 5,5,5 | NO (worse than x86_64) |
| x-py-interpreter-bolt: Ubuntu python3.12, black tests, mypy | 19.3 s, 13.6 s | 16.9 s, 12.4 s | -12 %, -9 % | 5,5,5 | NO |
| x-pytest-xdist-pgtpl: xdist -n 4, SQLAlchemy sql, base and engine tests | 107.9 s | 54.2 s | -49 % | 5,5,5 | KEEP |
| x-pytest-xdist-pgtpl: xdist -n 4, wagtail tests | 100.9 s | 93.9 s | -8 % | 2,1,4 | NO (see limits) |
| x-pytest-xdist-pgtpl: pit garage pg-template with 4 clones, wagtail tests | 100.9 s | 131.8 s | +27 % | 1,1,0 | NO |

The pit feature for each KEEP or MAYBE row:

- x-npm-env: set the quiet variables (audit, fund, update notifier, progress) for npm.
- x-pip-nocompile: use uv for pip installs. A PIP_COMPILE=0 setting is a smaller option.
- x-node-cache-shape: cache node_modules (key: lock file, Node version, platform), not ~/.npm.
- x-native-jobs: set the job count for node-gyp builds. Keep a ccache folder for native builds.
- x-py-cov-sysmon: use Python 3.14 for coverage. On 3.12, use line coverage and COVERAGE_CORE=sysmon.
- x-py-interpreter-bolt: offer a python-build-standalone interpreter.
- x-pytest-xdist-pgtpl: run pytest with -n set to the number of CPUs, when the suite is safe for it.

## Cancelled jobs

Two jobs of the full run were cancelled: x-py-cov-sysmon job 2 and job 3. Each job ran for
about 40 minutes and hit the `timeout-minutes: 40` limit of the job (the log shows
`The operation was canceled.` at 40 minutes). Job 1 of the same experiment ended at 30
minutes. One round has 8 test runs, and the 4 slow ones (default core, ctrace) take about 100 seconds each. A round takes about 8 minutes. Job 2 and job 3 were slower than job 1, so 5 rounds did not fit in 40 minutes. The reason for the speed difference was not measured. The jobs did not finish round 5. The result files of the cancelled jobs were uploaded and
hold 4 rounds. This is why x-py-cov-sysmon has fewer runs: job 1 has n = 5, job 2 and
job 3 have n = 3 or 4 (see the n column). The jobs were not run again.

## Limits

- x-py-cov-sysmon: the variant sysmon with branch coverage on Python 3.12 failed in every
  run (n = 0). Coverage 7.18 cannot measure branches with sys.monitoring on 3.12 and the
  project makes warnings errors. The gain of sysmon on 3.12 is measured with line coverage
  only, against off-line. Python 3.13 was not measured. The run times of 3.12 and 3.14
  are not a comparison between the two versions.
- x-pytest-xdist-pgtpl, wagtail: a run with test failures gives no time. 8 of 15 runs with
  xdist and 13 of 15 runs with pgtpl had failed tests (up to 4 tests). The failed tests were
  not saved, so the cause is not known. The numbers come from the few passing runs only.
  The result for pgtpl includes the template migration and 4 clones.
- x-node-cache-shape: save time has n = 1 for each job. The time of the download from the
  cache service is in restore_ms. The times of the GitHub cache depend on the service load.
- x-native-jobs: the ccache time is for a folder that an earlier identical build filled
  (all hits). The time to restore and save that folder is not in the numbers.
- x-py-interpreter-bolt: the interpreters differ in more than BOLT. Python 3.12.16 from
  setup-python uses PGO but not LTO or BOLT. The patch version of Ubuntu is 3.12.3. The time
  to download the interpreter is not in the numbers.
- x-npm-env: the gain for nest differs a lot between jobs (-8 % to -38 %). The cold cache
  gain is mostly the time of the audit request. The causes were not separated.
- x-pip-nocompile: the first import is slower without byte code (about 3 times for the
  requirements of d-tc-python, from 0.3 s to 0.9 s). The test time of wagtail is 3 % to 4 % longer.
- Not measured: macOS and Windows runners, runners with more than 4 vCPU, and larger
  projects. Cache entries of this experiment were deleted (the list of entries with the
  key prefix x3a- was empty after the run).
