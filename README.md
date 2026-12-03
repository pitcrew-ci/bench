# PitCrew bench

This repository holds the public benchmark of the PitCrew tools. It runs
paired jobs on GitHub-hosted runners. In each job, the same cell runs in
two or more variants on the same runner. The variant `off` is the
baseline.

**This repository has no measured result yet.**

## The four questions

1. How many seconds does `pit` save for a job that uses a database or
   another data store?
2. Which `pit` method reaches a container: a `services:` container, a
   `docker compose` stack, or a Testcontainers container?
3. Where does `pit` give no gain?
4. Where does `pit` break a job, and what must the user do then?

The bench gives the same weight to questions 3 and 4 as to questions 1
and 2. A cell with a bad result stays in the tables.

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
`jobs` and `salt`. At most 8 bench jobs run at the same time. Only one
campaign runs at a time. The collect workflow opens a pull request with
the aggregated results. A person reviews and merges it.

The workflow `campaign.yml` is not in the repository yet.

## Credits

The tools under test are PitCrew tools. The upstream projects that the
bench runs are in `UPSTREAMS.md`. The bench does not copy their code.

## License

Apache-2.0. See `LICENSE`.
