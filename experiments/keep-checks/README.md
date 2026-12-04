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

Not yet filled. See the pull request.
