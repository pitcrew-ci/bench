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

Not measured yet. The smoke runs (n = 1 or 2) only check the scripts. Their numbers are not
results.
