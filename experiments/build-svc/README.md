# Build and service experiments (X3c)

These experiments measure changes that can make image builds and database services faster in CI.
They measure only. pit gets a feature only when a change gives a gain of 10 % or more on a
realistic workload and is safe on a runner that is used for one job only.

Start the workflow `experiments-build-svc.yml` by hand. Each job runs the variants in turns
(off, variant, off, variant ...). The plan is 5 rounds for each job and 3 jobs for each experiment.
The main runner was ubuntu-24.04 (4 vCPU, 16 GB, Docker 28.0.4, buildx 0.39.1, compose 2.38.2,
overlay2, Azure host). The arm64 legs ran on ubuntu-24.04-arm. Hosts can differ between jobs,
so the results compare variants inside one job. The "job medians" in `agg.py --md` show the spread.

## Runs

- 47311103613: first short run (1 round, 1 job). Not a result.
- 47314247494: second short run after fixes. Not a result.
- 47317208702: the full run. Attempt 1 gave 44 successful jobs and 3 failed jobs.
  Attempt 2 re-ran the x-buildx-load job 1 only. GitHub also started the dependent cache jobs again.
  The tables use the data of attempt 1, and the x-buildx-load job 1 data of attempt 2.

## Results

Gain is the change of the median against "off". A minus sign means faster. The metric is the
time of the whole step, with all setup that the variant needs, unless the note says otherwise.
n is the count of measurements for the variant.

| Experiment | Variant | Median off | Median variant | Gain | n | Verdict | pit feature |
| --- | --- | --- | --- | --- | --- | --- | --- |
| x-db-coldstart (MySQL 8.4) | preinit data directory | 5.6 s | 1.9 s | -66 % | 15 | KEEP | Start database services from a pre-initialized data directory |
| x-db-coldstart (MariaDB 11) | preinit data directory | 5.1 s | 2.0 s | -60 % | 15 | KEEP | same |
| x-db-coldstart (MySQL, MariaDB) | skip time zone tables | 5.6 s, 5.1 s | 6.1 s, 4.3 s | +9 %, -16 % | 15 | NO | none |
| x-image-prepull-bg (postgres + redis) | background pull during install | 27.7 s | 22.4 s | -19 % | 15 | KEEP | Pull service images in the background while the install step runs |
| x-image-prepull-bg (mysql + elasticsearch) | background pull during install | 57.2 s | 45.5 s | -20 % | 15 | KEEP | same |
| x-multiarch-native (Go) | native legs instead of QEMU, amd64 and arm64 | 259 s (QEMU) | 29 s (slower leg) + 0.06 s merge | -89 % | 9 and 15 | KEEP | Native multi-arch build on a matrix of x64 and arm64 runners |
| x-multiarch-native (Python) | native legs instead of QEMU | 543 s (QEMU) | 71 s (slower leg) + 0.08 s merge | -87 % | 9 and 15 | KEEP | same |
| x-cache-mount-inject | save and restore BuildKit cache mounts | 60.7 s | 43.9 s (build 12.0 s + 15.7 s pack + 16.1 s inject + 1.6 s unpack) | -28 % | 15 | KEEP | Keep BuildKit cache mounts between jobs |
| x-buildx-load | default builder (docker driver), cold | 85.8 s (with builder setup) | 52.9 s | -38 % | 14 and 11 | KEEP | Use the default builder when no remote cache is needed |
| x-buildx-load | default builder, warm | 3.3 s | 2.4 s | -29 % | 14 | MAYBE | same (the gain is small in seconds) |
| x-buildx-load | containerd image store, cold | 85.8 s | 80.2 s | -7 % | 11 | NO | none |
| x-buildx-load | containerd image store, warm | 3.3 s | 4.4 s | +33 % | 13 | NO | none |
| x-buildkit-hostcache-bridge | host Go caches, flags match the image | 63.8 s build (+ 19.1 s context) | 21.8 s build (+ 19.1 s context) | -66 % build, about -36 % total | 15 | MAYBE | Feed host build caches into the image build. Needs the same flags in the host build |
| x-buildkit-hostcache-bridge | host Go caches, plain `go build` | 63.8 s | 59.9 s | -6 % | 15 | NO | none |
| x-copy-link | COPY --link, base image change (rebase) | 21.8 s | 3.0 s | -86 % | 15 | MAYBE | Add --link to COPY lines. Helps only when a base layer changes |
| x-copy-link | COPY --link, cold | 57.0 s | 55.6 s | -3 % | 15 | NO | none |
| x-buildkit-cache-backend | gha cache, mode=min, no source change | 32.1 s | 0.8 s | -98 % | 15 | MAYBE | Remote layer cache only for jobs that often build an unchanged tree |
| x-buildkit-cache-backend | gha cache, mode=min, source change | 26.3 s | 28.3 s | +8 % | 15 | NO | none |
| x-buildkit-cache-backend | gha cache, mode=max (also with zstd) | 26.3 s | 39.8 s | +51 % | 15 | NO | none |
| x-buildkit-cache-backend | registry cache, mode=max, zstd | 26.3 s | 34.1 s | +30 % | 15 | NO | none |
| x-buildkit-cache-backend | any cache, go.mod change | 38.1 s | 39.4 s to 66.7 s | +4 % to +75 % | 15 | NO | none |
| x-compose-bake | COMPOSE_BAKE true or false | 39.2 s | 39.1 s | -0.3 % | 15 | NO | none |

The registry cache numbers come from a 402 MB cache with 14 zstd layers.
The n of x-multiarch-native is 9 for the x64 legs, because the QEMU jobs ran 3 rounds each.
The full list of metrics (all medians, all job medians) is in the job artifacts and in the output of
`agg.py <dir> --md`.

## Notes by experiment

- x-db-coldstart: all variants use the pit garage preset (tmpfs data directory and others). The "preinit"
  image holds an initialized data directory that the start copies into the tmpfs. The work of the first
  schema load is the same in all variants (`work_ms`).
- x-image-prepull-bg: the install step is slower by 12 % when the pull runs at the same time. The sum
  is still lower, because the pull no longer waits for the install.
- x-multiarch-native: the legs of a native matrix run in parallel, so the wall time is the slower leg,
  the merge, and the start of the extra jobs (not measured). The cross compile of Go (43.7 s) is a
  third way. It needs no arm runner but is slower than the native legs.
- x-cache-mount-inject: the pack, the inject and the unpack steps cost 33 s. The build step alone
  is 80 % faster. The transfer to the actions cache (3 measurements) was 2.4 s to save and 2.6 s to
  restore for 289 MB. The change in each round is a go.mod line. A real version bump compiles more packages.
  The method comes from public earlier work, for example
  [reproducible-containers/buildkit-cache-dance](https://github.com/reproducible-containers/buildkit-cache-dance).
  This experiment uses the same idea with its own helper builds and contains no code from that project.
- x-buildx-load: the default builder does not support the gha or registry cache export. The "off"
  total contains the builder setup (4 s) in cold runs.
- x-buildkit-hostcache-bridge: the build step compiles 1 package instead of 1121 with matching flags.
  The context step to bring the host caches (about 19 s) is the cost. The plain host build shares no cache entry with the image.
- x-buildkit-cache-backend: the "off" variant has no remote cache. The cache only helps when the layer
  is the same. Export costs 0.2 s to 22 s.

## Failed jobs and reduced n

Three jobs of the full run failed in attempt 1. All three are x-buildx-load.

- Job 1: Docker Hub did not answer in 30 s (token request for moby/buildkit, "Client.Timeout exceeded").
  This is an external fault. The job was run again (attempt 2).
- Job 2 and job 3: the step timeout of 34 min stopped the job in the cold containerd build of round 5.
  A round takes about 7 min, because the cold builds are slow. The 5 rounds do not fit in 34 min.
  This is a defect in the experiment design. These jobs were not run again. Each job gave 5 rounds for
  off and docker, and 4 to 5 rounds for containerd.
- Attempt 2 of job 1 failed in the cold containerd build of round 4 with a containerd error
  ("failed to prepare extraction snapshot ... parent snapshot ... does not exist") after the switch to the
  containerd image store. It gave 4 rounds for off and docker, and 3 rounds for containerd.
- Attempt 2 also ran the cache jobs again. The job x-buildkit-cache-backend-src 2 stopped at the 34 min limit.
  The data of the cache jobs come from attempt 1 only.

Result: x-buildx-load has n = 14 (off and docker), 11 to 13 (containerd), not 15. The other experiments have n = 15.

## Limits

- One workload for each idea. The gains depend on the workload.
- The runners are hosted and shared. The speed of the network and the disk changes between jobs.
- The registry variant of x-buildkit-cache-backend pushed tags `x3c-*` to `ghcr.io/pitcrew-ci/bench-cache`.
  The token of the author had no permission to delete them. The maintainer must delete them.
- Metrics start at the build command. The time to start a job and to upload artifacts is not measured.

## Files

- `plan.py`: makes the job matrix. `lib.sh`, `pins.sh`: shared code and pinned versions.
- `x-*.sh`: one script for each experiment. `docker/`, `compose/`, `db/`: Dockerfiles and compose files.
- `agg.py`: reads the artifacts (`gh run download`) and prints a text table or a Markdown table (`--md`).
