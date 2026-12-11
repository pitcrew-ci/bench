<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/brand/banner-dark.svg">
  <img src=".github/brand/banner.svg" alt="PitCrew bench" width="100%">
</picture>

# PitCrew bench

This repository holds the public benchmark of the PitCrew tools. It runs
paired jobs on GitHub-hosted runners. In each job, the same cell runs in
two or more variants on the same runner. The variant `off` is the
baseline.

The folder `results/` holds the merged results: the campaign
`2026-12-pit-0.3.1`, the daily `census` files, `latest.json` and
`runner-index.json`. Each result names the run id of its jobs.

## The four questions

1. How many seconds does `pit` save for a job that uses a database or
   another data store?
2. Which `pit` method reaches a container: a `services:` container, a
   `docker compose` stack, or a Testcontainers container?
3. Where does `pit` give no gain?
4. Where does `pit` break a job, and what must the user do then?

The bench gives the same weight to questions 3 and 4 as to questions 1
and 2. A cell with a bad result stays in the tables.

## Suites

| Letter | Suite | Runner | Workflow |
| --- | --- | --- | --- |
| H | Host programs | `ubuntu-26.04` | `suite-host.yml` |
| S | `services:` containers | `ubuntu-26.04` | `suite-services.yml` |
| D | Docker setups | `ubuntu-26.04` | `suite-docker.yml` |
| R | Real upstream projects | `ubuntu-26.04` | `suite-real.yml` |
| N | Limits | `ubuntu-26.04` | `suite-negative.yml` |
| T | Toolchains (off by default) | `ubuntu-26.04` | `suite-toolchain.yml` |
| M | macOS (off by default) | `macos-15`, `macos-26`, `macos-15-intel` | `suite-macos.yml` |
| P | Side by side: standard job and pit job | `ubuntu-26.04` | `side-by-side.yml` |

Suite M runs the cells of `cells/M` on three macOS runner labels. Each
label has its own table. On macOS, `pit` sets no job-wide library
variable. A nosync variant of suite M starts its program with
`pit undercut exec`. The variant `tmpfs` uses the HFS+ RAM disk of `pit`.

## Labels

Each public number has one label.

- **measured**: the bench measured it. The row gives the campaign, the
  date, the number of pairs, the `pit` version and the runner label.
- **derived**: a calculation from measured numbers. The page gives the
  formula.
- **expected**: a statement about a result that the bench did not
  measure yet. It is text, not a number.
- **not measured**: the cell has no run.

Verdicts: `gain`, `slower`, `no clear difference`, `unstable`. Limit
words: `No gain`, `Smaller gain`, `Breaks`, `Not supported`,
`Not measured`.

## Layout

| Path | Content |
| --- | --- |
| `bench/` | the harness (Python, standard library only) |
| `cells/` | the cell list `cells.json` and one folder for each cell |
| `pairs/` | suite P: `projects.json` (the five projects) and `baseline.json` (what the latest tools already do) |
| `results/` | the merged results: campaigns, daily census files, `latest.json`, `runner-index.json` |
| `schema/attributes.md` | the attributes of the raw data |
| `bench.lock.json` | the `pit` version and the pinned action |
| `images.lock.json` | the digests of the service images |
| `UPSTREAMS.md` | the upstream projects, pins and licenses |

## Run a cell on your machine

1. Put a `pit` binary named `pit` on the `PATH`.
2. Run `python3 -m bench run --cell cells/H/h-sqlite --out out/h-sqlite --campaign local --window 0 --job-index 1 --local`.

Local numbers are not results of a campaign. Do not publish them.

## Start a campaign

A person starts a campaign with the workflow `campaign.yml`
(`workflow_dispatch`). The inputs are `campaign`, `window`, `suites`,
`job_indexes` and `salt`. At most 8 Linux bench jobs run at the same
time. Add the letter `M` to `suites` to run suite M. Suite M runs at the
same time as the Linux suites, with at most 5 macOS jobs. A macOS minute
costs 10 Linux minutes. Only one campaign runs at a time. The collect
workflow opens a pull request with the aggregated results. A person
reviews and merges it.

## Start a side-by-side run

Suite P compares two jobs of one project in one workflow run. The
standard job uses the latest actions and the built-in caches of the
latest tools. The pit job adds `pitcrew-ci/action` and only the recipes
that `pairs/baseline.json` keeps. A feature that a tool or the runner
image already has is not a pit gain.

1. Start the workflow `side-by-side.yml` (`workflow_dispatch`).
2. Set `campaign` and `round`. Set `warmup` to `true` for a warm-up round.
   The collector never uses a warm-up round.
3. Set `projects` to a list of ids from `pairs/projects.json`. The default
   runs all five, separated by commas without spaces. Set `salt` to give
   the pit caches a new key. After a salt change, run a warm-up round
   (`warmup` set to `true`) for both jobs before the measured rounds.
   The standard job keeps the setup-* cache keys of its action. The
   collector skips every warm-up round.
4. Wait until the run is complete. Start the next round after that.

Experiment pairs test one setting each. The file `pair-x-<id>.yml` has the
job `standard` and the job `<id>`. The job `<id>` is the same job plus the
one setting. Both sides turn the built-in cache of the setup action off and
use `actions/cache` with a key that has the side name and the `salt`, so the
sides never share a cache and a new salt gives both a cold cache. The input `experiments` names them (ids separated by commas,
no spaces). The default is empty, so no experiment runs. The experiments run
after `pg`, one after the other. Set `projects` to an id that does not
exist (for example `none`) to run only the experiments. The collector reads
the job `<id>` as the treated side. An idea that the latest tools already do
by default gets no pair; `pairs/baseline.json` has the reason.

| Id | Project of the standard job | One setting of the treated job |
| --- | --- | --- |
| `i5-threads` | `python` | `OMP_NUM_THREADS=1`, `OPENBLAS_NUM_THREADS=1`, `OMP_WAIT_POLICY=PASSIVE` |
| `i12-go-flags` | `go` | `GOFLAGS="-trimpath -vet=off"` |
| `i13-jvm` | `jvm` | `MAVEN_ARGS="-B -ntp -T 1C"` |
| `i15-node-cc` | `node` | `NODE_COMPILE_CACHE=/tmp/pit-cc` |
| `i1-apt` | `tauri-apps/tauri` (apt install step) | an apt settings file: no recommended packages, no language files, no man and doc files |
| `i2-postinstall` | `cypress-io/cypress-realworld-app` (`yarn install`) | `CYPRESS_INSTALL_BINARY=0`, `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1`, `PUPPETEER_SKIP_DOWNLOAD=1`, `HUSKY=0` |
| `i4-rust-env` | `BurntSushi/ripgrep` (`cargo test`) | `CARGO_INCREMENTAL=0`, `CARGO_PROFILE_DEV_DEBUG=line-tables-only`, `CARGO_PROFILE_DEV_SPLIT_DEBUGINFO=unpacked` |
| `i10-eslint` | `cypress-io/cypress-realworld-app` (`eslint .`) | `--concurrency auto --cache --cache-strategy content` with a restored cache file |
| `i3-cache-pr` | `BurntSushi/ripgrep` (`cargo test`, cache of `target`) | `actions/cache/restore` only: no save in the post step |
| `i9-compress` | 8 zstd files of random data, about 384 MB | `compression-level: 0` for `actions/upload-artifact` |
| `i14-testcontainers` | `spring-projects/spring-petclinic` (`MySqlIntegrationTests`) | `TESTCONTAINERS_CHECKS_DISABLE=true`, `TESTCONTAINERS_RYUK_DISABLED=true` |

The projects of the last four rows are in the section "Suite P experiments" of
`UPSTREAMS.md`, each with a pinned commit. The pair `i1-apt` has no cache on
either side, because an apt install has nothing to restore. The standard job of
`i2-postinstall` and `i10-eslint` caches the yarn download cache only.

The run title is `side-by-side <campaign> r<round>`. The collect workflow
runs `python3 -m bench side-by-side` and writes `side-by-side.json` and
`side-by-side-jobs.json` into the folder of the campaign. A pair needs two
jobs with the conclusion success and the same run attempt. The page
`side-by-side` shows the result.

## Credits

The tools under test are PitCrew tools. The upstream projects that the
bench runs are in `UPSTREAMS.md`. The bench does not copy their code.

## License

Apache-2.0. See `LICENSE`.
