# X7: Node install and start speed

This experiment measures how fast a Node job installs its packages and runs its first
project command on GitHub-hosted runners. It compares six setups on three pinned public
projects, on the labels `ubuntu-24.04` and `ubuntu-24.04-arm`. macOS is not part of it.

The workflow is `experiments-node-install.yml`. Start it by hand (`workflow_dispatch`).

## Projects

| Name | Project | Pin | Size | Project command |
| --- | --- | --- | --- | --- |
| helmet | `helmetjs/helmet` | `75f1a98ec3cf092cc985985efcc0479265c9fe32` | small library, 295 lock entries | `npm test` (eslint, node tests with tsx, prettier, tsc in parallel) |
| boiler | `brocoders/nestjs-boilerplate` | `9620f159eefe38f47747d02ab162852367c5472c` | mid-size NestJS app, 1298 lock entries | `eslint "{src,apps,libs,test}/**/*.ts"` |
| nest | `nestjs/nest` | `1d4240ead2bfd5535ed7b16c62303db80cc0eeaa` | large npm workspaces repository, 1628 lock entries | `tsc -b packages` |

All three projects have an npm `package-lock.json`. The licenses are MIT. The bench does not
copy their code.

## Variants and the state of each number

| Variant | What the clock measures | Cache state |
| --- | --- | --- |
| `npm` | restore of `~/.npm`, `npm ci`, project command | npm cache warm (restored) |
| `npm-quiet` | as `npm`, with `audit=false`, `fund=false`, `update-notifier=false`, `progress=false`, `loglevel=error` (the K5 setting of run 47377255656, and the log level) | npm cache warm (restored) |
| `pnpm` | restore of the pnpm store, `pnpm install --frozen-lockfile`, project command | pnpm store warm (restored) |
| `bun` | restore of the bun cache, `bun install --frozen-lockfile`, project command | bun cache warm (restored) |
| `nm` | restore of the `node_modules` folders, a no-op check of the lock file hash, project command | cache hit on the lock file hash |
| `ncc-cold` | project command with `NODE_COMPILE_CACHE` set to an empty folder | `node_modules` restored before the clock starts |
| `ncc-kept` | restore of the compile cache folder, project command with `NODE_COMPILE_CACHE` | compile cache from the prep job, `node_modules` restored before the clock starts |

Each restore uses the `@actions/cache` library, which is the code of `actions/cache`. The
restore time includes the download from the cache service and the unpack. The bytes restored
are the size of the cache archive.

The prep job also records one install with an empty cache for `npm`, `pnpm` and `bun`
(packages from the registry, n = 1 for each label). These numbers are not part of a verdict.

## Lock files for pnpm and bun

The prep job makes the lock files from the pinned `package-lock.json`:

- pnpm: `pnpm import` writes `pnpm-lock.yaml`. For a project with npm workspaces, the prep job
  first writes a `pnpm-workspace.yaml` with the same folders.
- bun: `bun pm migrate` writes `bun.lock`.

Each conversion runs with only `package-lock.json` in the folder. A made lock file is in the
project folder only during its own install, so a check such as `prettier --check .` does not
see it. A conversion is fair when
the conversion, the install with `--frozen-lockfile` and the project command all pass. If
one of them fails, the run jobs do not measure that variant, and the note `verify fair` gives
the reason. npm runs the build scripts of dependencies. pnpm and bun do not run them by default, and
pnpm 12 stops the install with `ERR_PNPM_IGNORED_BUILDS`. So that all three run the same
scripts, the prep job records the blocked packages. The pnpm install then gets
`--allow-build=<names>`, and the bun install is followed by `bun pm trust --all`. The time of
the scripts is part of the install time. The notes `verify pnpm allow_build` and
`verify bun blocked` give the packages.

## Method

- Each run job measures one project on one label. A round runs every variant once. The order
  of the variants rotates by one place in each round.
- Before each measurement the job removes all package caches, all `node_modules` folders, the
  build output (`git clean -ffdx`), the compile cache, the private temporary folder (tsx keeps
  a cache there), and empties the page cache.
- The project command runs with the same `node` (from `actions/setup-node`, Node 24; the `.nvmrc` of boiler asks for 24, and npm 10 of Node 22 refuses its lock file) for all
  variants.
- The pnpm and bun versions are pinned in `lib.sh`.
- A job stops its rounds when the next round does not fit in its time budget (`budget_s`).

Aggregate the result files of the jobs with:

```sh
python3 experiments/node-install/aggregate.py results/*/x7-results.txt
```

The table gives the pooled median, the IQR (Q1 to Q3), n, the gain of the medians and the
gain in each job. Verdict rule: SHIP when the variant median is lower, the IQRs do not overlap
and the gain in each job is negative, with n >= 5 on each side. NO when the variant median is equal or higher. MAYBE in
all other cases. A change inside the spread is not a SHIP.

## Plan of the full run

Defaults: 3 projects, 2 labels, 4 run jobs for each label and project, 4 rounds for each job.
This gives n = 16 for each variant, project and label. The run has 6 prep jobs, 24 run jobs,
one report job and one cleanup job. At most 10 jobs run at the same time.

In the smoke runs, one round took 66 s to 178 s, and a run job with one round took 1.5 to
3.5 minutes. A run job with 4 rounds takes about 15 minutes. The 24 run jobs run in 3 groups of
at most 10, so the full run takes about 1 hour. The budget of 2700 s for each job and the job
limit of 60 minutes keep the worst case below 3 hours. The cache entries of one run are about
1.7 GB.

## Results

All numbers come from run 47441940519 (branch exp/x7-node, 33 jobs, success). Each value is a time in
seconds, pooled from 4 run jobs with 4 rounds each, so n = 16 for each variant, project and label.
No job stopped early. Median and IQR (Q1 to Q3) are of the pooled samples. Gain is the change of
the medians. Job gains are the gains in each job against the base of the same job.

State of each number:

- npm, npm-quiet, pnpm, bun: the package cache or store is restored (warm). The restore is not in the install time.
- nm: the node_modules directory is restored. Install time is 0.
- ncc-cold: command only, empty compile cache. ncc-kept: command only, restored compile cache.
- Total time is the restore, the install and the project command.
- The page cache is emptied before each measurement.

Setup difference with K5: this run uses Node 24 and npm 11. K5 (run 47377255656) used Node 22 and npm 10.
The npm-quiet numbers are not the same setup. Do not compare them with K5 directly.

pnpm keeps build results in its store. With a warm store, the build scripts do not run again.
This is the normal pnpm behavior. It is part of the pnpm number. pnpm and bun are tools that
a user can switch to. They are not features of the pit. The numbers are facts, not advice.

Verdict rule: SHIP needs a lower variant median, no IQR overlap, a negative gain in each job,
and n of 5 or more on each side. A change inside the spread is not a SHIP.

Not measured: macOS, other Node versions, the time to save a cache entry, cache misses.
The prep cold installs (empty cache, n = 1 for each label) are notes, not verdicts.

### boiler, ubuntu-24.04 (4 run jobs)

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Job gains | Run id | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quiet settings, install | 8.3 s (8.2 s to 9.1 s) | 6.6 s (6.6 s to 7.4 s) | 16, 16 | -19.8 % | -19, -20, -20, -18 | 47441940519 | SHIP |
| quiet settings, total | 15.9 s (15.1 s to 16.6 s) | 14.4 s (13.4 s to 15.9 s) | 16, 16 | -9.2 % | -12, -9, -9, -7 | 47441940519 | MAYBE |
| pnpm, install | 8.3 s (8.2 s to 9.1 s) | 5.2 s (5.2 s to 5.5 s) | 16, 16 | -36.9 % | -38, -37, -37, -44 | 47441940519 | SHIP |
| pnpm, project command | 3.8 s (3.8 s to 4.2 s) | 3.7 s (3.7 s to 4.0 s) | 16, 16 | -2.2 % | -3, -2, -3, -5 | 47441940519 | MAYBE |
| pnpm, total | 15.9 s (15.1 s to 16.6 s) | 13.0 s (12.3 s to 13.3 s) | 16, 16 | -18.0 % | -19, -19, -17, -25 | 47441940519 | SHIP |
| bun, install | 8.3 s (8.2 s to 9.1 s) | 1.7 s (1.7 s to 1.8 s) | 16, 16 | -79.2 % | -80, -79, -79, -83 | 47441940519 | SHIP |
| bun, project command | 3.8 s (3.8 s to 4.2 s) | 3.8 s (3.8 s to 4.0 s) | 16, 16 | -0.1 % | -0, +0, -2, -4 | 47441940519 | MAYBE |
| bun, total | 15.9 s (15.1 s to 16.6 s) | 9.6 s (9.0 s to 9.8 s) | 16, 16 | -39.8 % | -43, -40, -40, -46 | 47441940519 | SHIP |
| node_modules hit, total | 15.9 s (15.1 s to 16.6 s) | 8.0 s (7.3 s to 8.1 s) | 16, 16 | -49.8 % | -55, -50, -49, -56 | 47441940519 | SHIP |
| compile cache cold against none, command | 3.9 s (3.8 s to 4.1 s) | 3.9 s (3.8 s to 4.1 s) | 16, 16 | +0.0 % | +0, -1, +0, -5 | 47441940519 | NO |
| compile cache kept against cold, command | 3.9 s (3.8 s to 4.1 s) | 3.6 s (3.5 s to 3.8 s) | 16, 16 | -6.4 % | -9, -6, -6, -5 | 47441940519 | SHIP |
| compile cache kept with its restore against none | 3.9 s (3.8 s to 4.1 s) | 5.7 s (5.1 s to 5.8 s) | 16, 16 | +46.2 % | +2, +47, +48, +19 | 47441940519 | NO |

| Variant | Restore | Restored MB | Install | Command | Total | n | Run id |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bun | 4.0 s | 66 | 1.7 s | 3.8 s | 9.6 s | 16 | 47441940519 |
| ncc-cold |  |  |  | 3.9 s | 3.9 s | 16 | 47441940519 |
| ncc-kept | 1.7 s | 2 |  | 3.6 s | 5.7 s | 16 | 47441940519 |
| nm | 3.8 s | 70 | 0.0 s | 3.9 s | 8.0 s | 16 | 47441940519 |
| npm | 3.2 s | 92 | 8.3 s | 3.8 s | 15.9 s | 16 | 47441940519 |
| npm-quiet | 3.8 s | 92 | 6.6 s | 3.8 s | 14.4 s | 16 | 47441940519 |
| pnpm | 3.7 s | 73 | 5.2 s | 3.7 s | 13.0 s | 16 | 47441940519 |

Prep, n = 1: install with an empty cache: bun 2.5 s, npm 36.1 s, pnpm 5.6 s. First command: bun 3.8 s, npm 3.6 s, pnpm 3.7 s.

### helmet, ubuntu-24.04 (4 run jobs)

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Job gains | Run id | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quiet settings, install | 13.1 s (11.8 s to 16.7 s) | 10.8 s (10.5 s to 12.1 s) | 16, 16 | -17.5 % | -9, -7, -25, -9 | 47441940519 | MAYBE |
| quiet settings, total | 35.1 s (31.9 s to 38.1 s) | 32.4 s (28.9 s to 35.2 s) | 16, 16 | -7.5 % | -2, -1, -9, -4 | 47441940519 | MAYBE |
| pnpm, install | 13.1 s (11.8 s to 16.7 s) | 1.4 s (1.2 s to 1.5 s) | 16, 16 | -89.3 % | -90, -87, -90, -91 | 47441940519 | SHIP |
| pnpm, project command | 18.3 s (16.5 s to 20.3 s) | 20.1 s (17.3 s to 20.9 s) | 16, 16 | +9.6 % | +3, +7, +3, +5 | 47441940519 | NO |
| pnpm, total | 35.1 s (31.9 s to 38.1 s) | 23.8 s (21.8 s to 25.6 s) | 16, 16 | -32.1 % | -30, -25, -34, -34 | 47441940519 | SHIP |
| bun, install | 13.1 s (11.8 s to 16.7 s) | 4.7 s (4.0 s to 4.7 s) | 16, 16 | -64.6 % | -64, -57, -67, -65 | 47441940519 | SHIP |
| bun, project command | 18.3 s (16.5 s to 20.3 s) | 19.6 s (17.4 s to 20.8 s) | 16, 16 | +7.2 % | +2, +8, +3, +6 | 47441940519 | NO |
| bun, total | 35.1 s (31.9 s to 38.1 s) | 27.1 s (23.3 s to 28.9 s) | 16, 16 | -22.8 % | -21, -18, -24, -23 | 47441940519 | SHIP |
| node_modules hit, total | 35.1 s (31.9 s to 38.1 s) | 22.1 s (19.8 s to 23.1 s) | 16, 16 | -36.9 % | -35, -35, -38, -37 | 47441940519 | SHIP |
| compile cache cold against none, command | 19.4 s (17.3 s to 20.8 s) | 19.1 s (17.2 s to 20.7 s) | 16, 16 | -1.7 % | -0, -1, -1, -2 | 47441940519 | MAYBE |
| compile cache kept against cold, command | 19.1 s (17.2 s to 20.7 s) | 18.4 s (16.6 s to 20.1 s) | 16, 16 | -3.9 % | -3, -4, -2, -3 | 47441940519 | MAYBE |
| compile cache kept with its restore against none | 19.4 s (17.3 s to 20.8 s) | 20.1 s (18.2 s to 21.4 s) | 16, 16 | +3.4 % | -0, +5, +3, +0 | 47441940519 | NO |

| Variant | Restore | Restored MB | Install | Command | Total | n | Run id |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bun | 1.8 s | 20 | 4.7 s | 19.6 s | 27.1 s | 16 | 47441940519 |
| ncc-cold |  |  |  | 19.1 s | 19.1 s | 16 | 47441940519 |
| ncc-kept | 1.1 s | 5 |  | 18.4 s | 20.1 s | 16 | 47441940519 |
| nm | 2.1 s | 18 | 0.0 s | 19.4 s | 22.1 s | 16 | 47441940519 |
| npm | 1.7 s | 31 | 13.1 s | 18.3 s | 35.1 s | 16 | 47441940519 |
| npm-quiet | 1.7 s | 31 | 10.8 s | 18.7 s | 32.4 s | 16 | 47441940519 |
| pnpm | 1.8 s | 21 | 1.4 s | 20.1 s | 23.8 s | 16 | 47441940519 |

Prep, n = 1: install with an empty cache: bun 5.1 s, npm 62.2 s, pnpm 10.8 s. First command: bun 20.1 s, npm 19.9 s, pnpm 20.9 s.

### nest, ubuntu-24.04 (4 run jobs)

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Job gains | Run id | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quiet settings, install | 8.4 s (8.3 s to 9.9 s) | 7.6 s (7.5 s to 9.0 s) | 16, 16 | -9.3 % | -9, -10, -8, -9 | 47441940519 | MAYBE |
| quiet settings, total | 18.2 s (17.3 s to 22.9 s) | 17.8 s (16.4 s to 24.2 s) | 16, 16 | -2.1 % | -5, -2, -4, +5 | 47441940519 | MAYBE |
| pnpm, install | 8.4 s (8.3 s to 9.9 s) | 2.4 s (2.3 s to 2.8 s) | 16, 16 | -71.3 % | -72, -76, -71, -71 | 47441940519 | SHIP |
| pnpm, project command | 7.0 s (6.9 s to 7.8 s) | 6.1 s (6.0 s to 6.8 s) | 16, 16 | -12.6 % | -12, -11, -13, -13 | 47441940519 | SHIP |
| pnpm, total | 18.2 s (17.3 s to 22.9 s) | 11.7 s (10.7 s to 13.8 s) | 16, 16 | -35.5 % | -38, -39, -38, -34 | 47441940519 | SHIP |
| bun, install | 8.4 s (8.3 s to 9.9 s) | 0.5 s (0.5 s to 0.6 s) | 16, 16 | -93.6 % | -94, -94, -94, -94 | 47441940519 | SHIP |
| bun, project command | 7.0 s (6.9 s to 7.8 s) | 6.9 s (6.8 s to 7.7 s) | 16, 16 | -0.9 % | -1, +1, -2, -1 | 47441940519 | MAYBE |
| bun, total | 18.2 s (17.3 s to 22.9 s) | 10.7 s (9.7 s to 12.9 s) | 16, 16 | -41.3 % | -44, -44, -44, -39 | 47441940519 | SHIP |
| node_modules hit, total | 18.2 s (17.3 s to 22.9 s) | 10.1 s (9.2 s to 12.9 s) | 16, 16 | -44.6 % | -47, -48, -46, -42 | 47441940519 | SHIP |
| compile cache cold against none, command | 6.9 s (6.8 s to 7.8 s) | 6.9 s (6.9 s to 7.9 s) | 16, 16 | +0.0 % | +1, +2, -1, +1 | 47441940519 | NO |
| compile cache kept against cold, command | 6.9 s (6.9 s to 7.9 s) | 6.8 s (6.8 s to 7.7 s) | 16, 16 | -0.9 % | -1, -1, -1, -0 | 47441940519 | MAYBE |
| compile cache kept with its restore against none | 6.9 s (6.8 s to 7.8 s) | 7.8 s (7.4 s to 9.1 s) | 16, 16 | +12.4 % | +8, +10, +6, +25 | 47441940519 | NO |

| Variant | Restore | Restored MB | Install | Command | Total | n | Run id |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bun | 3.2 s | 95 | 0.5 s | 6.9 s | 10.7 s | 16 | 47441940519 |
| ncc-cold |  |  |  | 6.9 s | 6.9 s | 16 | 47441940519 |
| ncc-kept | 0.7 s | 0 |  | 6.8 s | 7.8 s | 16 | 47441940519 |
| nm | 3.1 s | 99 | 0.0 s | 6.9 s | 10.1 s | 16 | 47441940519 |
| npm | 2.2 s | 113 | 8.4 s | 7.0 s | 18.2 s | 16 | 47441940519 |
| npm-quiet | 2.5 s | 113 | 7.6 s | 6.9 s | 17.8 s | 16 | 47441940519 |
| pnpm | 3.0 s | 117 | 2.4 s | 6.1 s | 11.7 s | 16 | 47441940519 |

Prep, n = 1: install with an empty cache: bun 1.5 s, npm 15.5 s, pnpm 3.0 s. First command: bun 6.8 s, npm 7.2 s, pnpm 6.1 s.

### boiler, ubuntu-24.04-arm (4 run jobs)

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Job gains | Run id | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quiet settings, install | 10.4 s (7.2 s to 13.6 s) | 8.6 s (5.7 s to 11.4 s) | 16, 16 | -16.9 % | -15, -20, -15, -21 | 47441940519 | MAYBE |
| quiet settings, total | 17.1 s (12.7 s to 20.7 s) | 14.9 s (11.3 s to 18.9 s) | 16, 16 | -12.6 % | -5, -11, -10, -10 | 47441940519 | MAYBE |
| pnpm, install | 10.4 s (7.2 s to 13.6 s) | 5.1 s (4.4 s to 6.1 s) | 16, 16 | -50.3 % | -52, -39, -56, -39 | 47441940519 | SHIP |
| pnpm, project command | 4.2 s (3.1 s to 5.5 s) | 4.1 s (3.0 s to 5.4 s) | 16, 16 | -2.8 % | -2, -3, -3, -0 | 47441940519 | MAYBE |
| pnpm, total | 17.1 s (12.7 s to 20.7 s) | 11.7 s (10.1 s to 13.5 s) | 16, 16 | -31.5 % | -32, -21, -36, -20 | 47441940519 | MAYBE |
| bun, install | 10.4 s (7.2 s to 13.6 s) | 1.8 s (1.3 s to 2.4 s) | 16, 16 | -82.3 % | -82, -82, -82, -82 | 47441940519 | SHIP |
| bun, project command | 4.2 s (3.1 s to 5.5 s) | 4.2 s (3.0 s to 5.5 s) | 16, 16 | -0.0 % | -1, -1, -1, -0 | 47441940519 | MAYBE |
| bun, total | 17.1 s (12.7 s to 20.7 s) | 9.7 s (7.2 s to 10.1 s) | 16, 16 | -43.0 % | -51, -43, -52, -43 | 47441940519 | SHIP |
| node_modules hit, total | 17.1 s (12.7 s to 20.7 s) | 6.6 s (5.8 s to 7.6 s) | 16, 16 | -61.4 % | -63, -54, -63, -54 | 47441940519 | SHIP |
| compile cache cold against none, command | 4.1 s (3.1 s to 5.5 s) | 4.1 s (3.1 s to 5.5 s) | 16, 16 | -0.2 % | -1, +1, +1, -0 | 47441940519 | MAYBE |
| compile cache kept against cold, command | 4.1 s (3.1 s to 5.5 s) | 4.0 s (2.9 s to 5.1 s) | 16, 16 | -4.1 % | -5, -7, -7, -4 | 47441940519 | MAYBE |
| compile cache kept with its restore against none | 4.1 s (3.1 s to 5.5 s) | 5.0 s (4.4 s to 5.7 s) | 16, 16 | +21.4 % | +5, +44, +4, +44 | 47441940519 | NO |

| Variant | Restore | Restored MB | Install | Command | Total | n | Run id |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bun | 2.6 s | 65 | 1.8 s | 4.2 s | 9.7 s | 16 | 47441940519 |
| ncc-cold |  |  |  | 4.1 s | 4.1 s | 16 | 47441940519 |
| ncc-kept | 1.0 s | 2 |  | 4.0 s | 5.0 s | 16 | 47441940519 |
| nm | 2.6 s | 69 | 0.0 s | 4.1 s | 6.6 s | 16 | 47441940519 |
| npm | 2.0 s | 92 | 10.4 s | 4.2 s | 17.1 s | 16 | 47441940519 |
| npm-quiet | 2.2 s | 92 | 8.6 s | 4.3 s | 14.9 s | 16 | 47441940519 |
| pnpm | 2.5 s | 73 | 5.1 s | 4.1 s | 11.7 s | 16 | 47441940519 |

Prep, n = 1: install with an empty cache: bun 2.6 s, npm 52.0 s, pnpm 5.7 s. First command: bun 4.9 s, npm 4.8 s, pnpm 4.7 s.

### helmet, ubuntu-24.04-arm (4 run jobs)

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Job gains | Run id | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quiet settings, install | 12.1 s (10.8 s to 12.7 s) | 10.6 s (8.9 s to 11.0 s) | 16, 16 | -12.2 % | -5, -11, -10, -12 | 47441940519 | MAYBE |
| quiet settings, total | 29.0 s (26.2 s to 30.9 s) | 27.9 s (24.2 s to 28.7 s) | 16, 16 | -3.9 % | -3, -6, -4, -6 | 47441940519 | MAYBE |
| pnpm, install | 12.1 s (10.8 s to 12.7 s) | 1.2 s (1.1 s to 1.2 s) | 16, 16 | -90.4 % | -84, -91, -89, -91 | 47441940519 | SHIP |
| pnpm, project command | 15.6 s (13.7 s to 16.2 s) | 16.2 s (14.2 s to 17.0 s) | 16, 16 | +3.8 % | +2, +4, +5, +4 | 47441940519 | NO |
| pnpm, total | 29.0 s (26.2 s to 30.9 s) | 18.7 s (16.9 s to 19.4 s) | 16, 16 | -35.5 % | -30, -34, -35, -37 | 47441940519 | SHIP |
| bun, install | 12.1 s (10.8 s to 12.7 s) | 3.6 s (3.2 s to 3.7 s) | 16, 16 | -70.6 % | -64, -70, -68, -71 | 47441940519 | SHIP |
| bun, project command | 15.6 s (13.7 s to 16.2 s) | 16.1 s (14.2 s to 16.7 s) | 16, 16 | +3.2 % | +1, +4, +2, +3 | 47441940519 | NO |
| bun, total | 29.0 s (26.2 s to 30.9 s) | 20.9 s (18.8 s to 22.0 s) | 16, 16 | -27.8 % | -23, -26, -28, -29 | 47441940519 | SHIP |
| node_modules hit, total | 29.0 s (26.2 s to 30.9 s) | 17.3 s (15.5 s to 17.9 s) | 16, 16 | -40.2 % | -36, -39, -39, -42 | 47441940519 | SHIP |
| compile cache cold against none, command | 16.1 s (14.0 s to 16.5 s) | 16.0 s (14.0 s to 16.8 s) | 16, 16 | -0.4 % | -2, -2, -1, +0 | 47441940519 | MAYBE |
| compile cache kept against cold, command | 16.0 s (14.0 s to 16.8 s) | 15.6 s (13.6 s to 16.3 s) | 16, 16 | -2.7 % | -0, -5, -1, -3 | 47441940519 | MAYBE |
| compile cache kept with its restore against none | 16.1 s (14.0 s to 16.5 s) | 16.2 s (14.6 s to 16.9 s) | 16, 16 | +0.9 % | +7, -4, +5, +0 | 47441940519 | NO |

| Variant | Restore | Restored MB | Install | Command | Total | n | Run id |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bun | 1.3 s | 20 | 3.6 s | 16.1 s | 20.9 s | 16 | 47441940519 |
| ncc-cold |  |  |  | 16.0 s | 16.0 s | 16 | 47441940519 |
| ncc-kept | 0.8 s | 4 |  | 15.6 s | 16.2 s | 16 | 47441940519 |
| nm | 1.3 s | 18 | 0.0 s | 16.1 s | 17.3 s | 16 | 47441940519 |
| npm | 1.2 s | 30 | 12.1 s | 15.6 s | 29.0 s | 16 | 47441940519 |
| npm-quiet | 1.3 s | 30 | 10.6 s | 15.6 s | 27.9 s | 16 | 47441940519 |
| pnpm | 1.2 s | 20 | 1.2 s | 16.2 s | 18.7 s | 16 | 47441940519 |

Prep, n = 1: install with an empty cache: bun 2.7 s, npm 38.5 s, pnpm 6.9 s. First command: bun 11.0 s, npm 10.3 s, pnpm 10.7 s.

### nest, ubuntu-24.04-arm (4 run jobs)

| Comparison | Base: median (IQR) | Variant: median (IQR) | n base, variant | Gain | Job gains | Run id | Verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| quiet settings, install | 13.1 s (12.8 s to 13.5 s) | 11.8 s (11.6 s to 12.3 s) | 16, 16 | -9.6 % | -10, -9, -6, -9 | 47441940519 | SHIP |
| quiet settings, total | 24.2 s (23.8 s to 25.0 s) | 22.9 s (22.4 s to 24.3 s) | 16, 16 | -5.2 % | -5, -6, -3, -5 | 47441940519 | MAYBE |
| pnpm, install | 13.1 s (12.8 s to 13.5 s) | 3.1 s (2.8 s to 3.3 s) | 16, 16 | -76.3 % | -75, -78, -75, -77 | 47441940519 | SHIP |
| pnpm, project command | 9.5 s (9.1 s to 9.8 s) | 8.4 s (8.0 s to 8.8 s) | 16, 16 | -11.9 % | -11, -14, -12, -11 | 47441940519 | SHIP |
| pnpm, total | 24.2 s (23.8 s to 25.0 s) | 13.9 s (13.3 s to 14.7 s) | 16, 16 | -42.3 % | -42, -44, -42, -44 | 47441940519 | SHIP |
| bun, install | 13.1 s (12.8 s to 13.5 s) | 0.8 s (0.7 s to 0.8 s) | 16, 16 | -94.1 % | -94, -95, -94, -94 | 47441940519 | SHIP |
| bun, project command | 9.5 s (9.1 s to 9.8 s) | 9.5 s (9.1 s to 10.0 s) | 16, 16 | -0.7 % | +0, -2, +1, +1 | 47441940519 | MAYBE |
| bun, total | 24.2 s (23.8 s to 25.0 s) | 12.8 s (12.4 s to 13.4 s) | 16, 16 | -47.0 % | -47, -49, -46, -47 | 47441940519 | SHIP |
| node_modules hit, total | 24.2 s (23.8 s to 25.0 s) | 12.0 s (11.6 s to 12.6 s) | 16, 16 | -50.4 % | -50, -51, -49, -50 | 47441940519 | SHIP |
| compile cache cold against none, command | 9.4 s (9.1 s to 9.9 s) | 9.4 s (9.0 s to 9.9 s) | 16, 16 | +0.6 % | -0, -2, +1, +1 | 47441940519 | NO |
| compile cache kept against cold, command | 9.4 s (9.0 s to 9.9 s) | 9.4 s (9.0 s to 10.0 s) | 16, 16 | -0.1 % | +0, +0, -1, -1 | 47441940519 | MAYBE |
| compile cache kept with its restore against none | 9.4 s (9.1 s to 9.9 s) | 10.1 s (9.6 s to 10.6 s) | 16, 16 | +7.4 % | +5, +4, +10, +8 | 47441940519 | NO |

| Variant | Restore | Restored MB | Install | Command | Total | n | Run id |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bun | 2.6 s | 93 | 0.8 s | 9.5 s | 12.8 s | 16 | 47441940519 |
| ncc-cold |  |  |  | 9.4 s | 9.4 s | 16 | 47441940519 |
| ncc-kept | 0.6 s | 0 |  | 9.4 s | 10.1 s | 16 | 47441940519 |
| nm | 2.6 s | 97 | 0.0 s | 9.4 s | 12.0 s | 16 | 47441940519 |
| npm | 1.8 s | 111 | 13.1 s | 9.5 s | 24.2 s | 16 | 47441940519 |
| npm-quiet | 1.7 s | 111 | 11.8 s | 9.6 s | 22.9 s | 16 | 47441940519 |
| pnpm | 2.5 s | 115 | 3.1 s | 8.4 s | 13.9 s | 16 | 47441940519 |

Prep, n = 1: install with an empty cache: bun 1.9 s, npm 21.4 s, pnpm 3.6 s. First command: bun 9.2 s, npm 9.1 s, pnpm 8.0 s.
