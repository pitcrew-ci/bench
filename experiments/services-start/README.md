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

Not measured yet.
