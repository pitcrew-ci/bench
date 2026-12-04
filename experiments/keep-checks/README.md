# X4: keep checks

These checks test the features that the X3 integration design wants to
build into `pit`: K1, K2, K5, K7 and K8. Each feature is a small shell
prototype in this folder. It is not `pit` code. The prototype does what
`pit` would do. The result says if the feature can ship.

The advice-only items (K3, K4, K6, K9, K10 and K11) are not in this
experiment.

## Method

- Workflow: `.github/workflows/experiments-keep-checks.yml`. The checks run
  one group after the other. Each group runs at most 3 jobs at the same time.
- Runner: `ubuntu-24.04` (x86_64). K2 also runs on `ubuntu-24.04-arm`.
- Each job runs the variants in turns (off, x, off, x). Even rounds run the
  variants in reverse order. Round 0 is a warm-up and is not recorded.
- Each measurement is one line: `exp <id> <variant> <metric>=<value>`.
  `agg.py` reads the result files and prints the median of each metric.
- Pinned workloads: `cli/cli` v2.106.1 and `gotify/server` v3.1.1 (K1),
  `nestjs/nest` and `helmetjs/helmet` (K5, K8), `unjs/defu` (pnpm in K5), the
  pinned base requirements of `apache/superset` (K8). The service images have
  the digests of `images.lock.json`.

| Check | Prototype | What it measures |
| --- | --- | --- |
| K1 | `mtime-blob.py` | `go test ./...` with a warm GOCACHE after a new checkout: off, `fixed`, `blob`. Count of cached packages, time of the step, time of the next `git status`. A data file that changes and keeps its size |
| K2 | `k2-shim.sh` | Setup of the Go and Node archives (`tar xz`) with and without the `igzip` shim. The install time of the package `isal` and the shim time are in the sum. Also the real steps `actions/setup-go` and `actions/setup-node` (`k2real` jobs). Bytes of `tar -czf` |
| K5 | `npm-env-apply.sh` | `npm ci` of nest and helmet with a warm and an empty npm cache, with and without the four variables that the step writes to `GITHUB_ENV`. `npm audit` as a direct command. A variable that the user set. One pnpm install |
| K7 | `k7-preinit.sh` | Time of "Initialize containers" in a real job with `services:` for mysql and mariadb: the official image and the pre-initialized image (the pull time is in the time). The first query. A job env that the image does not know |
| K8 | `k8-prepull.sh` | Total time of the install step plus `docker compose up --wait` with and without a background pull. A bad image name. A start during a running pull |

## How to read the files

- K7 has one job for each sample, because the runner starts the services one
  time in each job. `k7-collect.sh` reads the job logs after the run and
  writes the result lines (`init_ms`, `pull_ms`).
- The K7 image of the variant `preinit` is built in the run and pushed to
  `ghcr.io/pitcrew-ci/bench-cache` with the tag `x4-k7-<db>-<run id>-<attempt>`.
  The tags are not deleted by the workflow.
- Aggregate: `gh run download <run id> -D out` and then
  `python3 experiments/keep-checks/agg.py out --md --notes`.

## Results

Full run: 47377255656 (3 jobs for each check, 5 rounds, K7 15 jobs for each
database and variant, K2 real 5 jobs for each variant). The audit diagnosis
run is 47391874365. The gain is the change of the median of the stated metric.
The pass rule: a median gain of 10 % or more in at least 2 of 3 jobs, and each
"must be true" line holds. All numbers are from `agg.py` on the run artifacts.

| Check | Metric | Median off | Median variant | Gain | n | Run | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| K1 stable-mtime, cli/cli | test_ms | 9,499 ms | 1,238 ms (blob) | -87 % | 15 | 47377255656 | SHIP |
| K1 stable-mtime, gotify/server | test_ms | 7,870 ms | 3,032 ms (blob) | -61 % | 15 | 47377255656 | SHIP |
| K2 igzip, micro model x64 | total_ms | 4,045 ms | 6,985 ms (install) | +73 % | 15 | 47377255656 | NO-SHIP |
| K2 igzip, real jobs x64 | total_ms | 11,095 ms | 36,928 ms (install) | +233 % | 5 | 47377255656 | NO-SHIP |
| K5 quiet npm env, helmet cold | cold_ci_ms | 31,738 ms | 6,992 ms | -78 % | 15 | 47377255656 | SHIP (opt-in) |
| K5 quiet npm env, nest cold | cold_ci_ms | 13,925 ms | 10,039 ms | -28 % | 15 | 47377255656 | SHIP (opt-in) |
| K5 quiet npm env, helmet warm | warm_ci_ms | 7,334 ms | 6,337 ms | -13.6 % | 15 | 47377255656 | SHIP (opt-in) |
| K5 quiet npm env, nest warm | warm_ci_ms | 8,019 ms | 7,490 ms | -6.6 % | 15 | 47377255656 | SHIP (opt-in) |
| K7 preinit, mysql | init_ms | 20,255 ms | 16,218 ms | -20 % | 15 | 47377255656 | NO-SHIP |
| K7 preinit, mariadb | init_ms | 12,514 ms | 14,209 ms | +13 % | 15 | 47377255656 | NO-SHIP |
| K8 prepull, pg-redis | total_ms | 16,303 ms | 12,326 ms | -24 % | 15 | 47377255656 | SHIP |
| K8 prepull, mysql-es | total_ms | 76,045 ms | 66,065 ms | -13 % | 15 | 47377255656 | SHIP |

### K1 stable-mtime: SHIP

- The variants `fixed` and `blob` both cut the test time. The numbers for
  `fixed` are -87 % (cli) and -61 % (gotify).
- The number of cached packages rises from 229 to 266 (cli) and from 10 to 16
  (gotify). `git status` after the step is clean in all runs.
- The mutation check shows the risk. With `fixed`, a changed file with the same
  size gives a stale test result (`stale_result` = 1 in 3 of 3 jobs). With `blob`
  the result is fresh (`stale_result` = 0). The variant `blob` is the safe one.
- The step takes 45 ms (cli) and 25 ms (gotify) with `blob`.

### K2 igzip: NO-SHIP

- The runner image has no `igzip`. The install of the package `isal` adds about
  3.3 s (x64 micro model) and 6.9 s (arm) of setup. The extract gain is about
  0.9 s on x64.
- In the real jobs, the setup median is 28.6 s on x64. The real job time goes
  from 11.1 s to 36.9 s. The net gain is negative.
- `same_bytes` and `roundtrip_ok` are 1: the shim itself is correct.

### K5 quiet npm env: SHIP (opt-in)

- The cold `npm ci` gain is large (helmet -78 %, nest -28 %). The warm gain is
  small (helmet -13.6 %, nest -6.6 %). Nest warm is below the 10 % line, so the
  feature ships as opt-in.
- `user_var_stays` is 1: a variable that the user set is not changed.
- The summary lines in the log go from 2 to 0.
- The check `npm audit` must give the same report. `audit_same_report` is 1 in
  1 job of 3. The diagnosis run 47391874365 shows the reason in 2 of the 3 jobs.
  One entry (`@typescript-eslint/utils`) moves from line 52 to line 56. The
  content of the report is the same. The order of the entry is the only
  difference. The third job has no difference. The workflow prints this
  difference as `audit_diff` in the K5 log.

### K7 preinit in services: NO-SHIP

- mysql: -20 % init time, but the pull time of the off variant is noisy
  (median 12.2 s). mariadb: +13 %. The pre-initialized image is larger (mysql
  941 MB against 765 MB), so its pull is slower.
- The gain is only in the health check (`healthy_ms` -61 % and -68 %). The
  gain does not hold for the whole step.
- `db_created` is 0 in the variant `preinit`. This is the documented behavior
  when the job env has a database that the image does not know.

### K8 prepull: SHIP

- `up_ms` drops by 53 % (pg-redis) and 50 % (mysql-es). The install step is
  slower by 14 % and 18 %, because it shares the network with the pull.
  The total time still drops.
- A bad image name does not fail the job: `call_rc` is 0, `failed_lines` is 1
  and `start_after_bad_rc` is 0.
- A start during a running pull does not load a layer two times. The value
  `rx_mb` is the same for `single` and `overlap`: 194 MB (pg-redis) and 940 MB
  (mysql-es).

## Limits

- The prototypes are shell and Python scripts, not `pit` code.
- K1 uses a local clone of a pinned commit, not the `actions/checkout` step.
  Each variant has its own GOCACHE folder. A real `actions/cache` is not used.
- K2 real jobs use go 1.27.2 and node 22.23.3, because the runner image has
  newer versions. The arm real check has n = 1.
- K7 `preinit` keeps the data directory in a host folder, not in a tmpfs,
  because Docker removes a tmpfs when the container stops.
- K7 uses two job definitions (`k7-off`, `k7-preinit`), because the registry
  login does not work for the Docker Hub image. K7 results depend on the pull
  speed of the moment.
- The mutation, bad image and overlap checks have n = 3 (one for each job).
- The jobs ran on shared runners at one time of day. Other load can change the
  absolute times.
