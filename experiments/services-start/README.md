# X8: database start for a job, services entry or step start

This experiment measures which way to start a database gives the shortest job. The metric
is the time from the job start to the end of a fixed test workload. The databases are
PostgreSQL 17 and MySQL 8.4 (the pinned images of `images.lock.json`). The labels are
`ubuntu-24.04` and `ubuntu-24.04-arm`. macOS is not part of it.

The workflow is `experiments-services-start.yml`. Start it by hand (`workflow_dispatch`).

## Variants

The runner starts a `services:` entry before the first step. Thus one job holds one
variant, and one job gives one measurement.

| Variant | How the database starts | Database settings |
| --- | --- | --- |
| `svc-default` | `services:` entry with the health options of the GitHub documentation example (`--health-interval 10s --health-retries 5`; postgres `pg_isready`, mysql `mysqladmin ping`) | image defaults |
| `svc-tuned` | `services:` entry with the health options of `pit garage preset` (2 s interval, start period, start interval 200 ms for postgres and 500 ms for mysql), as in the docs recipe "Health start interval for services" | image defaults |
| `svc-garage` | `services:` entry as `pit garage preset NAME --format services` prints it (pit 0.4.1): tuned health options, `command` with the server flags, data folder on tmpfs | garage preset |
| `step-garage` | `pitcrew-ci/action` v0.4.1 with `prepull` (first step after the start mark), then the install step, then `docker run` with `pit garage preset NAME --format docker-args --health` and a 0.1 s poll for "healthy" | garage preset |
| `step-seccomp` | as `step-garage`, and the action also runs `undercut: fast` with `seccomp: file`; `docker run` gets `--security-opt seccomp=$PIT_SECCOMP_PROFILE` | garage preset and the no-sync seccomp profile |
| `bg-garage` | a prototype of an action input: `pitcrew-ci/action` installs pit, the next step starts `docker run` with the same preset in the background (pull and start), then the checkout and the install step run, then a step waits for "healthy" with a 0.1 s poll | garage preset |
| `bg-pit` | PostgreSQL only: as `bg-garage`, but with the real command: `pit garage start` in the background and `pit garage start --wait` after the install step. The input `pit_ref` names the pit commit. The job downloads that binary, so it does a little more work than a job with a released pit | garage preset |

Run 47446446819 does not hold `bg-garage`. That run used the action v0.4.1. The workflow now
uses v0.4.6 (pit 0.4.5). The input `images` selects the images of that run (`published`) or
the main keys of `images.lock.json` (`current`).

`pit garage preset` has no `--security-opt` flag. The `docker-args` output is a list of
`docker run` arguments, so the job puts `--security-opt` before it. `undercut: fast` also
sets `LD_PRELOAD` with the no-sync library for the later steps, so the install step of
`step-seccomp` runs with it. This is part of the variant.

`pit garage preset` takes a tag (`--version`) and no digest. The job replaces the image
word `NAME:TAG` of the output with the pinned `NAME@sha256:...` reference.

`svc-garage` is a fifth variant. It separates two causes: the start method (services
entry or step) and the database settings (garage preset or image defaults).

## Workload

- Install step: a new venv and `pip install --require-hashes --no-cache-dir -r cells/S/requirements.txt`
  (the pinned client packages of suite S).
- Database test: a `SELECT 1` wait over TCP (`ready.py`), then the suite S driver of the
  database (`cells/S/s-postgres/driver.py` with 1000 cases, `cells/S/s-mysql/driver.py`
  with 300 cases). Each case creates a schema or database with 3 tables and indexes, makes
  40 single-row commits, truncates and drops it.

## Metrics

Time 0 is `started_at` of the job in the GitHub API (1 s resolution). The other times come
from the runner clock (epoch ms). The two clocks are not the same clock; the API value has
up to 1 s of rounding.

| Metric | Meaning |
| --- | --- |
| `job_ms` | job start to the end of the database test (the main metric) |
| `healthy_ms` | job start to the first `health_status: healthy` event of the container (Docker event log) |
| `first_ms` | job start to the start of the first step (for the services variants it holds "Initialize containers") |
| `install_ms` | the install step alone |
| `start_ms` | step variants: `docker run` to "healthy" |
| `ready_ms` | the `SELECT 1` wait before the test |
| `work_ms` | the database test alone |

## Order

`plan.py` makes one matrix entry for each round, variant, database and label. In round r
the variant order is rotated left by r - 1 places. The jobs start in the order of the list.

## Run and aggregate

    gh workflow run experiments-services-start.yml -R pitcrew-ci/bench --ref <branch> -f rounds=10
    gh run download <id> -R pitcrew-ci/bench -D <dir> -p 'x8-*'
    python3 experiments/services-start/aggregate.py <dir>/x8-jobs/jobs.jsonl <dir>/x8-res-*/x8-results.txt

## Results

Run 47446446819 (`workflow_dispatch`, 12 rounds). It has 240 measurement jobs: n = 12 for each
variant, database and label. All jobs ended with success. No job was re-run. No measurement
is missing. Every number below comes from this run. All cells show the median and, in
brackets, the quartiles Q1 to Q3 (the IQR is the range between them).

The base of the main comparison is `svc-default`, the `services:` entry of the GitHub
documentation example. A verdict is SHIP only when the variant median is lower, the IQRs do
not overlap (variant Q3 is lower than base Q1), and n is 5 or more on each side. A change
inside the spread is not a SHIP.

### Summary

- Job time (`job_ms`) against `svc-default`, the change of the median in the four cells
  (two databases, two labels):
  - `svc-tuned`: -4.5 % to -26.9 %. SHIP in 2 cells (postgres), MAYBE in 2 cells (mysql).
    The mysql IQRs overlap the base.
  - `svc-garage`: -33.3 % to -39.2 %. SHIP in 4 cells.
  - `step-garage`: -45.1 % to -51.2 %. SHIP in 4 cells.
  - `step-seccomp`: -43.2 % to -51.6 %. SHIP in 4 cells.
- Start method with the same preset: `step-garage` against `svc-garage` gives -13.6 % to
  -23.4 %. SHIP in 3 cells, MAYBE in 1 cell (mysql, arm: the IQRs overlap).
- Seccomp profile: `step-seccomp` against `step-garage` gives +7.5 % to -6.8 %. NO in 2
  cells, MAYBE in 2 cells. No cell shows a SHIP. The profile gives no gain that is larger
  than the spread.
- `svc-tuned` cuts the time to healthy (`healthy_ms`) by 10.3 % to 49.9 % (SHIP in 4 cells).
  The gain in `job_ms` is smaller, because the test alone does not change.
- The garage settings cut the test alone (`work_ms`) of `svc-garage` against `svc-default`
  by 33.9 % to 63.8 %. SHIP in 3 cells, MAYBE in 1 cell (postgres, x64).

### Answer for each database

- PostgreSQL 17: on x64 the shortest median job time is `step-garage` (27.0 s). On arm it is
  `step-seccomp` (26.7 s) with `step-garage` at 27.0 s. Both step variants are far ahead of
  every `services:` variant. The lead of the first step variant over the second one is MAYBE
  in both cells, so the choice between them is open.
- MySQL 8.4: on x64 `step-garage` and `step-seccomp` have the same median (31.0 s), so the
  lead is NO. On arm the shortest median is `step-seccomp` (29.9 s) against `step-garage`
  (32.0 s). The lead is MAYBE.
- In all four cells, `step-garage` beats `svc-garage` by 13.6 % to 23.4 %. The data supports
  this order: garage preset in a step, then garage preset in a `services:` entry, then
  `services:` with tuned health options, then the documentation example. The seccomp profile
  gives no gain that is larger than the spread.

### Results of run 47446446819

#### mysql, ubuntu-24.04

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 56.5 s (51.2 s to 66.2 s) | 26.3 s (24.5 s to 28.0 s) | 30.8 s (29.5 s to 31.8 s) | 6.6 s (6.4 s to 7.3 s) |  | 0.1 s (0.1 s to 0.1 s) | 15.0 s (11.4 s to 26.6 s) |
| svc-tuned | 12 | 46.6 s (44.4 s to 60.4 s) | 22.3 s (20.8 s to 23.4 s) | 22.9 s (21.4 s to 30.2 s) | 6.7 s (6.4 s to 6.9 s) |  | 0.1 s (0.0 s to 0.1 s) | 11.8 s (11.3 s to 20.2 s) |
| svc-garage | 12 | 37.7 s (36.1 s to 41.6 s) | 20.9 s (19.3 s to 22.2 s) | 23.7 s (20.6 s to 27.2 s) | 6.6 s (6.5 s to 7.1 s) |  | 0.1 s (0.1 s to 0.1 s) | 5.4 s (5.2 s to 6.1 s) |
| step-garage | 12 | 31.0 s (30.5 s to 33.3 s) | 24.9 s (24.0 s to 27.9 s) | 4.1 s (2.3 s to 4.5 s) | 8.2 s (7.8 s to 10.9 s) | 8.2 s (7.9 s to 8.5 s) | 0.1 s (0.1 s to 0.1 s) | 5.4 s (5.2 s to 7.6 s) |
| step-seccomp | 12 | 31.0 s (29.7 s to 32.8 s) | 24.6 s (23.2 s to 27.6 s) | 2.9 s (2.7 s to 4.2 s) | 8.3 s (7.5 s to 10.0 s) | 7.7 s (7.3 s to 8.1 s) | 0.1 s (0.0 s to 0.1 s) | 5.2 s (5.1 s to 6.8 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, tuned health options (job_ms) | 56.5 s (51.2 s to 66.2 s) | 46.6 s (44.4 s to 60.4 s) | 12, 12 | -17.6 % | 10 of 12 | MAYBE |
| services, garage preset (job_ms) | 56.5 s (51.2 s to 66.2 s) | 37.7 s (36.1 s to 41.6 s) | 12, 12 | -33.3 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 56.5 s (51.2 s to 66.2 s) | 31.0 s (30.5 s to 33.3 s) | 12, 12 | -45.1 % | 12 of 12 | SHIP |
| step start with seccomp profile (job_ms) | 56.5 s (51.2 s to 66.2 s) | 31.0 s (29.7 s to 32.8 s) | 12, 12 | -45.0 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 37.7 s (36.1 s to 41.6 s) | 31.0 s (30.5 s to 33.3 s) | 12, 12 | -17.7 % | 12 of 12 | SHIP |
| seccomp profile against none, step start (job_ms) | 31.0 s (30.5 s to 33.3 s) | 31.0 s (29.7 s to 32.8 s) | 12, 12 | +0.2 % | 7 of 12 | NO |
| tuned health options, time to healthy (healthy_ms) | 26.3 s (24.5 s to 28.0 s) | 22.3 s (20.8 s to 23.4 s) | 12, 12 | -15.5 % | 10 of 12 | SHIP |
| garage settings, database test alone (work_ms) | 15.0 s (11.4 s to 26.6 s) | 5.4 s (5.2 s to 6.1 s) | 12, 12 | -63.8 % | 12 of 12 | SHIP |
| seccomp profile, database test alone (work_ms) | 5.4 s (5.2 s to 7.6 s) | 5.2 s (5.1 s to 6.8 s) | 12, 12 | -4.8 % | 9 of 12 | MAYBE |

Shortest median job time: step-garage (31.0 s).

#### postgres, ubuntu-24.04

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 51.2 s (47.7 s to 55.1 s) | 21.0 s (20.6 s to 22.3 s) | 25.0 s (24.2 s to 25.7 s) | 6.7 s (6.6 s to 7.2 s) |  | 0.1 s (0.1 s to 0.2 s) | 16.1 s (11.1 s to 22.7 s) |
| svc-tuned | 12 | 39.8 s (35.0 s to 45.0 s) | 10.5 s (10.1 s to 11.9 s) | 11.9 s (11.3 s to 13.2 s) | 6.9 s (6.6 s to 7.6 s) |  | 0.2 s (0.1 s to 0.2 s) | 16.3 s (11.2 s to 24.2 s) |
| svc-garage | 12 | 33.8 s (32.3 s to 35.1 s) | 12.3 s (11.7 s to 13.1 s) | 13.7 s (12.9 s to 14.4 s) | 7.0 s (6.7 s to 7.6 s) |  | 0.1 s (0.1 s to 0.2 s) | 9.6 s (7.9 s to 12.2 s) |
| step-garage | 12 | 27.0 s (25.3 s to 28.3 s) | 17.9 s (16.4 s to 19.4 s) | 3.9 s (2.7 s to 4.3 s) | 7.2 s (7.1 s to 7.5 s) | 2.1 s (1.7 s to 2.6 s) | 0.1 s (0.1 s to 0.1 s) | 7.7 s (7.6 s to 7.9 s) |
| step-seccomp | 12 | 29.1 s (27.1 s to 31.5 s) | 18.0 s (15.9 s to 19.4 s) | 3.1 s (2.6 s to 4.2 s) | 7.9 s (7.0 s to 9.2 s) | 2.1 s (1.4 s to 2.3 s) | 0.1 s (0.1 s to 0.2 s) | 8.9 s (7.7 s to 15.9 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, tuned health options (job_ms) | 51.2 s (47.7 s to 55.1 s) | 39.8 s (35.0 s to 45.0 s) | 12, 12 | -22.3 % | 11 of 12 | SHIP |
| services, garage preset (job_ms) | 51.2 s (47.7 s to 55.1 s) | 33.8 s (32.3 s to 35.1 s) | 12, 12 | -33.9 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 51.2 s (47.7 s to 55.1 s) | 27.0 s (25.3 s to 28.3 s) | 12, 12 | -47.2 % | 12 of 12 | SHIP |
| step start with seccomp profile (job_ms) | 51.2 s (47.7 s to 55.1 s) | 29.1 s (27.1 s to 31.5 s) | 12, 12 | -43.2 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 33.8 s (32.3 s to 35.1 s) | 27.0 s (25.3 s to 28.3 s) | 12, 12 | -20.1 % | 12 of 12 | SHIP |
| seccomp profile against none, step start (job_ms) | 27.0 s (25.3 s to 28.3 s) | 29.1 s (27.1 s to 31.5 s) | 12, 12 | +7.5 % | 2 of 12 | NO |
| tuned health options, time to healthy (healthy_ms) | 21.0 s (20.6 s to 22.3 s) | 10.5 s (10.1 s to 11.9 s) | 12, 12 | -49.9 % | 12 of 12 | SHIP |
| garage settings, database test alone (work_ms) | 16.1 s (11.1 s to 22.7 s) | 9.6 s (7.9 s to 12.2 s) | 12, 12 | -40.1 % | 8 of 12 | MAYBE |
| seccomp profile, database test alone (work_ms) | 7.7 s (7.6 s to 7.9 s) | 8.9 s (7.7 s to 15.9 s) | 12, 12 | +16.4 % | 4 of 12 | NO |

Shortest median job time: step-garage (27.0 s).

#### mysql, ubuntu-24.04-arm

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 61.0 s (55.5 s to 64.2 s) | 26.7 s (25.8 s to 27.5 s) | 30.6 s (29.6 s to 31.5 s) | 6.6 s (6.1 s to 7.2 s) |  | 0.1 s (0.1 s to 0.1 s) | 21.2 s (18.3 s to 25.6 s) |
| svc-tuned | 12 | 58.2 s (49.9 s to 61.5 s) | 23.9 s (21.5 s to 25.1 s) | 30.2 s (27.0 s to 30.9 s) | 6.5 s (5.9 s to 7.3 s) |  | 0.1 s (0.0 s to 0.1 s) | 20.8 s (14.9 s to 22.3 s) |
| svc-garage | 12 | 37.1 s (32.1 s to 42.0 s) | 21.4 s (19.6 s to 23.9 s) | 22.4 s (21.0 s to 26.0 s) | 6.2 s (6.0 s to 6.7 s) |  | 0.1 s (0.0 s to 0.1 s) | 7.8 s (4.3 s to 8.3 s) |
| step-garage | 12 | 32.0 s (28.8 s to 33.9 s) | 23.7 s (22.2 s to 25.2 s) | 2.5 s (2.3 s to 2.7 s) | 7.8 s (7.2 s to 8.3 s) | 11.6 s (10.5 s to 12.6 s) | 0.1 s (0.1 s to 0.1 s) | 8.0 s (6.5 s to 8.4 s) |
| step-seccomp | 12 | 29.9 s (24.8 s to 32.2 s) | 22.2 s (20.6 s to 24.4 s) | 2.5 s (2.3 s to 2.7 s) | 6.8 s (6.0 s to 7.7 s) | 10.7 s (10.4 s to 11.7 s) | 0.1 s (0.0 s to 0.1 s) | 7.3 s (4.3 s to 8.0 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, tuned health options (job_ms) | 61.0 s (55.5 s to 64.2 s) | 58.2 s (49.9 s to 61.5 s) | 12, 12 | -4.5 % | 8 of 12 | MAYBE |
| services, garage preset (job_ms) | 61.0 s (55.5 s to 64.2 s) | 37.1 s (32.1 s to 42.0 s) | 12, 12 | -39.2 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 61.0 s (55.5 s to 64.2 s) | 32.0 s (28.8 s to 33.9 s) | 12, 12 | -47.5 % | 12 of 12 | SHIP |
| step start with seccomp profile (job_ms) | 61.0 s (55.5 s to 64.2 s) | 29.9 s (24.8 s to 32.2 s) | 12, 12 | -51.0 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 37.1 s (32.1 s to 42.0 s) | 32.0 s (28.8 s to 33.9 s) | 12, 12 | -13.6 % | 9 of 12 | MAYBE |
| seccomp profile against none, step start (job_ms) | 32.0 s (28.8 s to 33.9 s) | 29.9 s (24.8 s to 32.2 s) | 12, 12 | -6.8 % | 8 of 12 | MAYBE |
| tuned health options, time to healthy (healthy_ms) | 26.7 s (25.8 s to 27.5 s) | 23.9 s (21.5 s to 25.1 s) | 12, 12 | -10.3 % | 12 of 12 | SHIP |
| garage settings, database test alone (work_ms) | 21.2 s (18.3 s to 25.6 s) | 7.8 s (4.3 s to 8.3 s) | 12, 12 | -63.4 % | 12 of 12 | SHIP |
| seccomp profile, database test alone (work_ms) | 8.0 s (6.5 s to 8.4 s) | 7.3 s (4.3 s to 8.0 s) | 12, 12 | -9.8 % | 9 of 12 | MAYBE |

Shortest median job time: step-seccomp (29.9 s).

#### postgres, ubuntu-24.04-arm

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 55.2 s (50.8 s to 56.5 s) | 21.2 s (21.0 s to 21.7 s) | 25.4 s (24.7 s to 25.7 s) | 6.5 s (6.2 s to 6.9 s) |  | 0.2 s (0.2 s to 0.2 s) | 21.4 s (18.7 s to 23.1 s) |
| svc-tuned | 12 | 40.4 s (30.8 s to 50.1 s) | 12.2 s (11.3 s to 12.7 s) | 13.3 s (12.5 s to 13.9 s) | 6.4 s (5.0 s to 7.4 s) |  | 0.2 s (0.1 s to 0.2 s) | 20.3 s (11.6 s to 28.7 s) |
| svc-garage | 12 | 35.2 s (34.4 s to 36.0 s) | 11.9 s (11.4 s to 12.5 s) | 13.3 s (12.8 s to 13.9 s) | 6.6 s (6.4 s to 7.0 s) |  | 0.2 s (0.2 s to 0.2 s) | 14.2 s (13.8 s to 14.3 s) |
| step-garage | 12 | 27.0 s (20.8 s to 28.1 s) | 13.3 s (12.8 s to 14.3 s) | 2.5 s (2.2 s to 2.9 s) | 7.8 s (6.4 s to 8.2 s) | 1.8 s (1.3 s to 2.5 s) | 0.2 s (0.1 s to 0.2 s) | 13.1 s (6.5 s to 14.3 s) |
| step-seccomp | 12 | 26.7 s (20.0 s to 28.0 s) | 13.3 s (12.8 s to 14.0 s) | 2.5 s (2.4 s to 2.8 s) | 7.2 s (5.8 s to 7.7 s) | 1.7 s (1.5 s to 2.6 s) | 0.2 s (0.1 s to 0.2 s) | 12.8 s (6.5 s to 13.8 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, tuned health options (job_ms) | 55.2 s (50.8 s to 56.5 s) | 40.4 s (30.8 s to 50.1 s) | 12, 12 | -26.9 % | 11 of 12 | SHIP |
| services, garage preset (job_ms) | 55.2 s (50.8 s to 56.5 s) | 35.2 s (34.4 s to 36.0 s) | 12, 12 | -36.2 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 55.2 s (50.8 s to 56.5 s) | 27.0 s (20.8 s to 28.1 s) | 12, 12 | -51.2 % | 12 of 12 | SHIP |
| step start with seccomp profile (job_ms) | 55.2 s (50.8 s to 56.5 s) | 26.7 s (20.0 s to 28.0 s) | 12, 12 | -51.6 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 35.2 s (34.4 s to 36.0 s) | 27.0 s (20.8 s to 28.1 s) | 12, 12 | -23.4 % | 10 of 12 | SHIP |
| seccomp profile against none, step start (job_ms) | 27.0 s (20.8 s to 28.1 s) | 26.7 s (20.0 s to 28.0 s) | 12, 12 | -0.9 % | 6 of 12 | MAYBE |
| tuned health options, time to healthy (healthy_ms) | 21.2 s (21.0 s to 21.7 s) | 12.2 s (11.3 s to 12.7 s) | 12, 12 | -42.4 % | 12 of 12 | SHIP |
| garage settings, database test alone (work_ms) | 21.4 s (18.7 s to 23.1 s) | 14.2 s (13.8 s to 14.3 s) | 12, 12 | -33.9 % | 9 of 12 | SHIP |
| seccomp profile, database test alone (work_ms) | 13.1 s (6.5 s to 14.3 s) | 12.8 s (6.5 s to 13.8 s) | 12, 12 | -2.2 % | 6 of 12 | MAYBE |

Shortest median job time: step-seccomp (26.7 s).

## Not measured

- macOS runners and Windows runners.
- Other database versions than postgres 17 and mysql 8.4.
- Other install steps than the pinned pip install of suite S.
- A cached image (a runner image with the database image already in it).
- The containerd image store.
- The time after the workload (the post steps and the stop of the containers).

## Limits

- The job start comes from the GitHub API (1 s resolution). The other times come from the
  runner clock. The two clocks are not the same clock.
- The hosted runners are shared. The spread inside one cell is large for some variants (for
  example `work_ms` of the `services:` variants with image defaults). The round order is
  rotated to spread the load, but it does not remove the noise.
- `svc-default` uses `pg_isready` and `mysqladmin ping` over the Unix socket. They can report
  healthy before TCP works. The column "Ready wait" shows the wait that follows (0.1 s to
  0.2 s in all cells).
- The `step-garage` and `step-seccomp` jobs pull the image in the `prepull` step, as the
  `services:` jobs do in "Initialize containers". There is no image cache in any variant.

## Pins check

This change also edits `bench.lock.json`: the key `experiment_actions` allows the action
ref v0.4.1 in `experiments-*.yml` files only. The campaign stays on v0.3.1.

## Results of the background start (run 51311157344)

Run 51311157344 (`workflow_dispatch`, 12 rounds, `images=current`) measures `bg-garage` on
`ubuntu-26.04` and `ubuntu-26.04-arm` with PostgreSQL 19 and MySQL 9.7. It has 192
measurement jobs: n = 12 for each variant, database and label. All jobs ended with success.
No job was re-run.

- Against `svc-default`, `bg-garage` changes the median job time by -47.8 % to -52.9 %.
  SHIP in 4 cells.
- Against `svc-garage` (the same preset in a `services:` entry): -20.9 % to -26.7 %. SHIP in
  4 cells.
- Against `step-garage` (the docs recipe), the result is mixed. The table shows the
  difference of the two jobs of each round: the median and a 95 % bootstrap interval
  (10000 resamples of the rounds). A negative value means that `bg-garage` is faster.

| Database | Label | Job time, `bg-garage` minus `step-garage` | Faster in | Verdict of the table below |
| --- | --- | --- | --- | --- |
| PostgreSQL 19 | `ubuntu-26.04` | -3.3 s [-7.0, 1.1] | 8 of 12 | MAYBE |
| PostgreSQL 19 | `ubuntu-26.04-arm` | -5.5 s [-10.6, -2.5] | 11 of 12 | SHIP |
| MySQL 9.7 | `ubuntu-26.04` | -1.5 s [-3.7, 0.2] | 9 of 12 | MAYBE |
| MySQL 9.7 | `ubuntu-26.04-arm` | +1.6 s [0.3, 3.5] | 3 of 12 | NO |

- With PostgreSQL, the wait after the install step is 1.1 s (median) on each label. The
  recipe needs 6.2 s and 4.4 s there.
- With MySQL, the wait is about as long as the start of the recipe. The background start
  does not hide the start time of MySQL. The experiment does not show the cause.
- The install step is slower by the median in 3 of 4 cells (+13.8 % to +21.8 %). A probable
  cause is the database start at the same time. The exception is MySQL on `ubuntu-26.04` (-5.3 %).

### Tables of run 51311157344

#### mysql, ubuntu-26.04

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 55.0 s (49.3 s to 60.6 s) | 26.8 s (24.1 s to 28.0 s) | 31.3 s (28.6 s to 32.0 s) | 5.5 s (5.1 s to 6.0 s) |  | 0.1 s (0.0 s to 0.1 s) | 16.9 s (15.1 s to 21.8 s) |
| svc-garage | 12 | 36.3 s (34.9 s to 42.8 s) | 22.0 s (21.0 s to 22.9 s) | 25.2 s (22.8 s to 28.4 s) | 6.1 s (5.5 s to 6.3 s) |  | 0.1 s (-0.5 s to 0.1 s) | 5.2 s (4.5 s to 6.4 s) |
| step-garage | 12 | 30.1 s (29.2 s to 31.1 s) | 23.9 s (23.6 s to 24.6 s) | 2.6 s (2.3 s to 3.0 s) | 8.2 s (7.7 s to 8.5 s) | 10.4 s (10.0 s to 13.1 s) | 0.1 s (0.1 s to 0.1 s) | 6.5 s (4.9 s to 6.5 s) |
| bg-garage | 12 | 28.7 s (27.1 s to 30.2 s) | 22.4 s (22.0 s to 24.3 s) | 2.6 s (2.1 s to 3.1 s) | 7.8 s (7.1 s to 7.9 s) | 9.9 s (8.8 s to 13.7 s) | 0.1 s (0.0 s to 0.1 s) | 5.1 s (4.4 s to 6.4 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, garage preset (job_ms) | 55.0 s (49.3 s to 60.6 s) | 36.3 s (34.9 s to 42.8 s) | 12, 12 | -34.0 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 55.0 s (49.3 s to 60.6 s) | 30.1 s (29.2 s to 31.1 s) | 12, 12 | -45.3 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 36.3 s (34.9 s to 42.8 s) | 30.1 s (29.2 s to 31.1 s) | 12, 12 | -17.1 % | 12 of 12 | SHIP |
| background start, garage preset (job_ms) | 55.0 s (49.3 s to 60.6 s) | 28.7 s (27.1 s to 30.2 s) | 12, 12 | -47.8 % | 12 of 12 | SHIP |
| background start against services, same preset (job_ms) | 36.3 s (34.9 s to 42.8 s) | 28.7 s (27.1 s to 30.2 s) | 12, 12 | -20.9 % | 12 of 12 | SHIP |
| background start against step start, same preset (job_ms) | 30.1 s (29.2 s to 31.1 s) | 28.7 s (27.1 s to 30.2 s) | 12, 12 | -4.6 % | 9 of 12 | MAYBE |
| background start, install step alone (install_ms) | 8.2 s (7.7 s to 8.5 s) | 7.8 s (7.1 s to 7.9 s) | 12, 12 | -5.3 % | 9 of 12 | MAYBE |
| garage settings, database test alone (work_ms) | 16.9 s (15.1 s to 21.8 s) | 5.2 s (4.5 s to 6.4 s) | 12, 12 | -69.0 % | 12 of 12 | SHIP |

Shortest median job time: bg-garage (28.7 s).

#### postgres, ubuntu-26.04

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 54.5 s (50.2 s to 58.9 s) | 22.1 s (21.1 s to 23.2 s) | 26.6 s (25.0 s to 27.7 s) | 5.4 s (5.0 s to 6.0 s) |  | 0.1 s (0.1 s to 0.2 s) | 22.7 s (16.6 s to 26.5 s) |
| svc-garage | 12 | 33.6 s (31.1 s to 35.9 s) | 13.7 s (11.8 s to 14.9 s) | 15.1 s (13.4 s to 16.2 s) | 5.4 s (5.0 s to 5.7 s) |  | 0.2 s (0.1 s to 0.4 s) | 11.8 s (8.7 s to 12.1 s) |
| step-garage | 12 | 27.8 s (25.2 s to 32.0 s) | 17.2 s (16.4 s to 18.8 s) | 2.5 s (2.3 s to 2.8 s) | 6.2 s (5.4 s to 6.8 s) | 6.2 s (5.3 s to 7.6 s) | 0.2 s (0.1 s to 0.2 s) | 10.6 s (8.2 s to 12.1 s) |
| bg-garage | 12 | 25.8 s (23.9 s to 27.6 s) | 14.4 s (13.0 s to 15.5 s) | 2.7 s (2.2 s to 3.0 s) | 7.5 s (7.2 s to 8.7 s) | 1.1 s (0.5 s to 2.1 s) | 0.1 s (0.1 s to 0.2 s) | 9.5 s (8.7 s to 12.4 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, garage preset (job_ms) | 54.5 s (50.2 s to 58.9 s) | 33.6 s (31.1 s to 35.9 s) | 12, 12 | -38.4 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 54.5 s (50.2 s to 58.9 s) | 27.8 s (25.2 s to 32.0 s) | 12, 12 | -49.1 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 33.6 s (31.1 s to 35.9 s) | 27.8 s (25.2 s to 32.0 s) | 12, 12 | -17.3 % | 11 of 12 | MAYBE |
| background start, garage preset (job_ms) | 54.5 s (50.2 s to 58.9 s) | 25.8 s (23.9 s to 27.6 s) | 12, 12 | -52.7 % | 12 of 12 | SHIP |
| background start against services, same preset (job_ms) | 33.6 s (31.1 s to 35.9 s) | 25.8 s (23.9 s to 27.6 s) | 12, 12 | -23.1 % | 11 of 12 | SHIP |
| background start against step start, same preset (job_ms) | 27.8 s (25.2 s to 32.0 s) | 25.8 s (23.9 s to 27.6 s) | 12, 12 | -7.0 % | 8 of 12 | MAYBE |
| background start, install step alone (install_ms) | 6.2 s (5.4 s to 6.8 s) | 7.5 s (7.2 s to 8.7 s) | 12, 12 | +21.8 % | 1 of 12 | NO |
| garage settings, database test alone (work_ms) | 22.7 s (16.6 s to 26.5 s) | 11.8 s (8.7 s to 12.1 s) | 12, 12 | -48.2 % | 11 of 12 | SHIP |

Shortest median job time: bg-garage (25.8 s).

#### mysql, ubuntu-26.04-arm

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 58.5 s (48.9 s to 66.5 s) | 24.4 s (23.9 s to 25.7 s) | 29.0 s (27.5 s to 30.3 s) | 6.0 s (5.0 s to 6.2 s) |  | 0.1 s (0.0 s to 0.1 s) | 22.5 s (13.2 s to 29.2 s) |
| svc-garage | 12 | 40.7 s (35.1 s to 44.4 s) | 20.4 s (19.8 s to 21.7 s) | 25.6 s (20.3 s to 29.0 s) | 6.4 s (6.3 s to 6.8 s) |  | 0.1 s (0.1 s to 0.1 s) | 7.3 s (6.9 s to 7.4 s) |
| step-garage | 12 | 27.5 s (26.6 s to 29.8 s) | 21.8 s (20.7 s to 22.8 s) | 2.7 s (2.6 s to 2.8 s) | 5.7 s (5.1 s to 6.7 s) | 11.4 s (10.7 s to 11.6 s) | 0.1 s (0.0 s to 0.1 s) | 6.9 s (4.1 s to 7.0 s) |
| bg-garage | 12 | 29.8 s (27.8 s to 31.4 s) | 22.4 s (20.6 s to 23.8 s) | 2.6 s (2.4 s to 2.8 s) | 6.9 s (6.1 s to 7.3 s) | 11.1 s (10.2 s to 11.2 s) | 0.1 s (0.1 s to 0.1 s) | 7.2 s (6.9 s to 7.4 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, garage preset (job_ms) | 58.5 s (48.9 s to 66.5 s) | 40.7 s (35.1 s to 44.4 s) | 12, 12 | -30.4 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 58.5 s (48.9 s to 66.5 s) | 27.5 s (26.6 s to 29.8 s) | 12, 12 | -53.0 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 40.7 s (35.1 s to 44.4 s) | 27.5 s (26.6 s to 29.8 s) | 12, 12 | -32.5 % | 12 of 12 | SHIP |
| background start, garage preset (job_ms) | 58.5 s (48.9 s to 66.5 s) | 29.8 s (27.8 s to 31.4 s) | 12, 12 | -49.0 % | 12 of 12 | SHIP |
| background start against services, same preset (job_ms) | 40.7 s (35.1 s to 44.4 s) | 29.8 s (27.8 s to 31.4 s) | 12, 12 | -26.7 % | 12 of 12 | SHIP |
| background start against step start, same preset (job_ms) | 27.5 s (26.6 s to 29.8 s) | 29.8 s (27.8 s to 31.4 s) | 12, 12 | +8.5 % | 3 of 12 | NO |
| background start, install step alone (install_ms) | 5.7 s (5.1 s to 6.7 s) | 6.9 s (6.1 s to 7.3 s) | 12, 12 | +20.2 % | 4 of 12 | NO |
| garage settings, database test alone (work_ms) | 22.5 s (13.2 s to 29.2 s) | 7.3 s (6.9 s to 7.4 s) | 12, 12 | -67.6 % | 12 of 12 | SHIP |

Shortest median job time: step-garage (27.5 s).

#### postgres, ubuntu-26.04-arm

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 56.4 s (54.3 s to 59.8 s) | 20.7 s (20.4 s to 22.0 s) | 25.0 s (24.0 s to 25.4 s) | 6.0 s (5.4 s to 6.6 s) |  | 0.2 s (0.2 s to 0.2 s) | 24.5 s (23.3 s to 25.6 s) |
| svc-garage | 12 | 35.0 s (31.9 s to 35.8 s) | 11.2 s (10.8 s to 12.0 s) | 12.6 s (12.2 s to 13.3 s) | 5.8 s (5.0 s to 6.2 s) |  | 0.2 s (0.2 s to 0.2 s) | 15.2 s (12.6 s to 15.5 s) |
| step-garage | 12 | 31.0 s (29.4 s to 31.7 s) | 15.2 s (14.1 s to 15.8 s) | 2.5 s (2.0 s to 3.0 s) | 6.4 s (5.5 s to 6.5 s) | 4.4 s (4.2 s to 4.9 s) | 0.2 s (0.1 s to 0.2 s) | 15.2 s (14.4 s to 15.6 s) |
| bg-garage | 12 | 26.6 s (20.5 s to 27.5 s) | 12.8 s (11.8 s to 13.1 s) | 2.6 s (2.3 s to 2.9 s) | 7.2 s (6.5 s to 7.7 s) | 1.1 s (0.4 s to 2.0 s) | 0.2 s (0.1 s to 0.2 s) | 14.2 s (6.7 s to 14.8 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, garage preset (job_ms) | 56.4 s (54.3 s to 59.8 s) | 35.0 s (31.9 s to 35.8 s) | 12, 12 | -38.0 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 56.4 s (54.3 s to 59.8 s) | 31.0 s (29.4 s to 31.7 s) | 12, 12 | -45.1 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 35.0 s (31.9 s to 35.8 s) | 31.0 s (29.4 s to 31.7 s) | 12, 12 | -11.4 % | 9 of 12 | SHIP |
| background start, garage preset (job_ms) | 56.4 s (54.3 s to 59.8 s) | 26.6 s (20.5 s to 27.5 s) | 12, 12 | -52.9 % | 12 of 12 | SHIP |
| background start against services, same preset (job_ms) | 35.0 s (31.9 s to 35.8 s) | 26.6 s (20.5 s to 27.5 s) | 12, 12 | -24.0 % | 10 of 12 | SHIP |
| background start against step start, same preset (job_ms) | 31.0 s (29.4 s to 31.7 s) | 26.6 s (20.5 s to 27.5 s) | 12, 12 | -14.3 % | 11 of 12 | SHIP |
| background start, install step alone (install_ms) | 6.4 s (5.5 s to 6.5 s) | 7.2 s (6.5 s to 7.7 s) | 12, 12 | +13.8 % | 4 of 12 | NO |
| garage settings, database test alone (work_ms) | 24.5 s (23.3 s to 25.6 s) | 15.2 s (12.6 s to 15.5 s) | 12, 12 | -38.1 % | 10 of 12 | SHIP |

Shortest median job time: bg-garage (26.6 s).

## Results of pit garage start (run 53166880408)

Run 53166880408 (`workflow_dispatch`, 12 rounds, `images=current`) measures the variant
`bg-pit` with pit at commit 8b74ae95e1c0ae8e003eed90279a33b9dc9d394e, before the release of
the command. It has 96 measurement jobs with PostgreSQL 19: n = 12 for each variant and
label. All jobs ended with success. No job was re-run.

- Against `svc-default`, `bg-pit` changes the median job time by -45.0 % (x64) and -48.1 %
  (arm). SHIP in 2 cells.
- Against `svc-garage` (the same preset in a `services:` entry): -15.6 % (SHIP, x64) and
  -17.7 % (MAYBE, arm).
- Against `step-garage` (the docs recipe), the difference of the two jobs of each round
  (median and 95 % bootstrap interval) is -2.6 s [-6.1, 4.1] on x64, faster in 7 of 12
  rounds, and -2.5 s [-3.4, -1.2] on arm, faster in 12 of 12. The gain is not proven on x64.
- The wait after the install step is 0.8 s (x64) and 0.3 s (arm) by the median.

### Tables of run 53166880408

#### postgres, ubuntu-26.04

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 48.4 s (46.7 s to 53.2 s) | 21.6 s (20.2 s to 23.0 s) | 26.7 s (24.4 s to 27.9 s) | 5.5 s (5.4 s to 5.9 s) |  | 0.2 s (0.1 s to 0.2 s) | 15.9 s (11.6 s to 21.6 s) |
| svc-garage | 12 | 31.5 s (30.3 s to 34.8 s) | 13.5 s (11.7 s to 14.7 s) | 15.0 s (13.0 s to 16.1 s) | 5.6 s (5.3 s to 6.0 s) |  | 0.1 s (0.1 s to 0.2 s) | 10.2 s (8.1 s to 12.3 s) |
| step-garage | 12 | 28.8 s (25.7 s to 31.4 s) | 17.9 s (16.9 s to 18.7 s) | 3.3 s (2.4 s to 4.2 s) | 6.2 s (5.8 s to 6.9 s) | 6.3 s (4.5 s to 7.2 s) | 0.1 s (0.1 s to 0.2 s) | 11.6 s (8.2 s to 11.8 s) |
| bg-pit | 12 | 26.6 s (25.6 s to 29.5 s) | 15.2 s (14.4 s to 16.3 s) | 2.7 s (2.5 s to 3.2 s) | 7.9 s (7.7 s to 8.8 s) | 0.8 s (0.0 s to 2.3 s) | 0.2 s (0.2 s to 0.2 s) | 11.1 s (9.7 s to 11.7 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, garage preset (job_ms) | 48.4 s (46.7 s to 53.2 s) | 31.5 s (30.3 s to 34.8 s) | 12, 12 | -34.8 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 48.4 s (46.7 s to 53.2 s) | 28.8 s (25.7 s to 31.4 s) | 12, 12 | -40.4 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 31.5 s (30.3 s to 34.8 s) | 28.8 s (25.7 s to 31.4 s) | 12, 12 | -8.6 % | 9 of 12 | MAYBE |
| pit garage start (job_ms) | 48.4 s (46.7 s to 53.2 s) | 26.6 s (25.6 s to 29.5 s) | 12, 12 | -45.0 % | 12 of 12 | SHIP |
| pit garage start against services, same preset (job_ms) | 31.5 s (30.3 s to 34.8 s) | 26.6 s (25.6 s to 29.5 s) | 12, 12 | -15.6 % | 12 of 12 | SHIP |
| pit garage start against step start, same preset (job_ms) | 28.8 s (25.7 s to 31.4 s) | 26.6 s (25.6 s to 29.5 s) | 12, 12 | -7.6 % | 7 of 12 | MAYBE |
| garage settings, database test alone (work_ms) | 15.9 s (11.6 s to 21.6 s) | 10.2 s (8.1 s to 12.3 s) | 12, 12 | -36.2 % | 11 of 12 | MAYBE |

Shortest median job time: bg-pit (26.6 s).

#### postgres, ubuntu-26.04-arm

| Variant | n | Job (to end of test) | Healthy | First step | Install | Start (step) | Ready wait | Test alone |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| svc-default | 12 | 53.9 s (50.4 s to 56.8 s) | 20.5 s (20.3 s to 21.0 s) | 24.8 s (24.3 s to 25.2 s) | 5.6 s (5.0 s to 6.4 s) |  | 0.2 s (0.1 s to 0.2 s) | 23.0 s (19.2 s to 23.8 s) |
| svc-garage | 12 | 34.0 s (28.3 s to 35.0 s) | 11.6 s (10.9 s to 11.9 s) | 13.0 s (12.3 s to 13.6 s) | 5.4 s (4.6 s to 6.1 s) |  | 0.2 s (0.1 s to 0.2 s) | 14.1 s (6.9 s to 14.6 s) |
| step-garage | 12 | 31.4 s (30.1 s to 31.7 s) | 16.0 s (15.1 s to 16.4 s) | 3.2 s (2.2 s to 3.4 s) | 6.3 s (6.0 s to 6.7 s) | 4.8 s (4.2 s to 5.0 s) | 0.2 s (0.2 s to 0.3 s) | 14.5 s (14.2 s to 14.7 s) |
| bg-pit | 12 | 28.0 s (27.5 s to 29.1 s) | 13.4 s (13.2 s to 14.2 s) | 2.8 s (2.7 s to 3.1 s) | 7.0 s (6.7 s to 7.6 s) | 0.3 s (0.0 s to 0.8 s) | 0.2 s (0.2 s to 0.2 s) | 14.3 s (13.5 s to 14.7 s) |

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Round wins | Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| services, garage preset (job_ms) | 53.9 s (50.4 s to 56.8 s) | 34.0 s (28.3 s to 35.0 s) | 12, 12 | -36.9 % | 12 of 12 | SHIP |
| step start, garage preset and prepull (job_ms) | 53.9 s (50.4 s to 56.8 s) | 31.4 s (30.1 s to 31.7 s) | 12, 12 | -41.8 % | 12 of 12 | SHIP |
| step start against services, same preset (job_ms) | 34.0 s (28.3 s to 35.0 s) | 31.4 s (30.1 s to 31.7 s) | 12, 12 | -7.7 % | 8 of 12 | MAYBE |
| pit garage start (job_ms) | 53.9 s (50.4 s to 56.8 s) | 28.0 s (27.5 s to 29.1 s) | 12, 12 | -48.1 % | 12 of 12 | SHIP |
| pit garage start against services, same preset (job_ms) | 34.0 s (28.3 s to 35.0 s) | 28.0 s (27.5 s to 29.1 s) | 12, 12 | -17.7 % | 10 of 12 | MAYBE |
| pit garage start against step start, same preset (job_ms) | 31.4 s (30.1 s to 31.7 s) | 28.0 s (27.5 s to 29.1 s) | 12, 12 | -10.8 % | 12 of 12 | SHIP |
| garage settings, database test alone (work_ms) | 23.0 s (19.2 s to 23.8 s) | 14.1 s (6.9 s to 14.6 s) | 12, 12 | -38.9 % | 10 of 12 | SHIP |

Shortest median job time: bg-pit (28.0 s).
