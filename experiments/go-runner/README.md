# Go, kernel, apt and runner-label experiments (X3b)

These experiments measure changes that can make CI jobs faster on GitHub hosted runners.
They measure only. pit gets a feature only when a change gives a gain of 10 % or more on a
realistic workload and is safe on a runner that is used for one job only.

Start the workflow `experiments-go-runner.yml` by hand (inputs: `experiments`, `jobs`,
`rounds`). Each job runs the variants in turns (off, variant, off, variant ...), with one
round 0 that warms the caches and is not recorded where the text says so, then 5 recorded
rounds. Each experiment has 3 jobs. The workflow runs at most 3 jobs at the same time.

The scripts print one line for each measurement: `exp <id> <variant> <metric>=<value>`.
`../docker/summary.py` makes a table from these lines.

Runs: 47314422004 (all experiments, 5 rounds, 3 jobs each). Smoke runs with 1 round:
47310200221 and 47312325007 (not in the table).

## Runners

- ubuntu-24.04: 4 vCPU, 16 GB, kernel 7.0.0-1020-azure or 7.0.0-1018-aws. The CPU changed
  from job to job: AMD EPYC 7763, 9V74 and 9V45 (Azure) and Intel Xeon 6975P (AWS). The swap
  changed too: a 3 GB `/swapfile`, a 3 GB `zram0`, or no swap.
- ubuntu-24.04-arm: 4 vCPU (Neoverse-N2), 16 GB, kernel 7.0.0-1020-azure.
- windows-2025: 4 vCPU, 16 GB, OS 10.0.26100.
- Go 1.27.4, cargo 1.100.1, gcc 13.3.0, GNU ld 2.42, LLD 18.1.3, mold 2.30.0, Node 22.23.5.
- The root file system of the Linux runners is ext4 with
  `nobarrier,journal_async_commit,commit=30,data=writeback`. THP is `madvise`.

Because the hosts differ, each gain below compares the variants inside one job. "Per job"
gives the gain of the median in each job.

## Results

Gain = (median off - median variant) / median off. A positive gain is faster.

| Experiment | Workload | Median off | Median variant | Gain | Per job | n | Verdict |
|---|---|---|---|---|---|---|---|
| x-go-testcache-mtime: fixed file times (2000-01-01) after checkout | `go test ./...` of cli/cli v2.106.1, warm GOCACHE, new extract | 9,884 ms | 4,255 ms | +57.0 % | 58, 57, 54 % | 15 | KEEP |
| x-go-gc: GOGC=400 GOMEMLIMIT=10GiB | cold `go build ./cmd/gh` of cli/cli | 45,215 ms | 47,076 ms | -4.1 % | -4, -4, -5 % | 15 | NO |
| x-go-gc: GOGC=400 for the tools only (toolexec) | same | 45,215 ms | 47,645 ms | -5.4 % | -5, -5, -4 % | 15 | NO |
| x-go-test-nodwarf: `-ldflags=-w` | `go test -run '^$' ./...` of cli/cli after a change in pkg/cmdutil | 56,497 ms | 54,273 ms | +3.9 % | 1, -1, 4 % | 15 | NO |
| x-go-test-nodwarf: `-ldflags='-s -w'` | same | 56,497 ms | 55,003 ms | +2.6 % | 1, -1, 3 % | 15 | NO |
| x-go-test-nodwarf: `-vet=off` | same | 56,497 ms | 49,460 ms | +12.5 % | 13, 10, 13 % | 15 | MAYBE |
| x-go-cgo-linker: lld | `go test -run '^$' ./...` of gotify/server v3.1.1 (cgo, sqlite3) after a change in model | 6,096 ms | 5,601 ms | +8.1 % | 7, 8, 9 % | 15 | NO |
| x-go-cgo-linker: lld, `-race` | same with `-race` | 7,974 ms | 7,395 ms | +7.3 % | 6, 7, 5 % | 15 | NO |
| x-go-cgo-linker: mold (`-race`) | same | 6,096 (7,974) ms | 6,053 (7,744) ms | +0.7 (+2.9) % | 3, 1, 2 % | 15 | NO |
| x-apt-lean: lean (Ubuntu sources only, no translations, no update hooks, unsafe-io, no docs) | `apt-get update` + `apt-get install` of 7 packages (131 new packages) | 11,920 ms | 7,966 ms | +33.2 % | 0, 34, 14 % | 15 | MAYBE |
| x-apt-lean: lean, update only | `apt-get update` | 2,504 ms | 1,517 ms | +39.4 % | 37, 72, 38 % | 15 | (part) |
| x-apt-lean: nodoc (path-exclude man, doc, locale) | update + install | 11,920 ms | 9,258 ms | +22.3 % | 10, 23, 2 % | 15 | NO |
| x-writeback: dirty ratios 50/80, long expiry | zstd restore of the Go caches of hugo (1.27 GB, 36,467 files) + `cargo build` of ripgrep | 10,551 ms | 10,513 ms | +0.4 % | 1, 1, 0 % | 15 | NO |
| x-writeback: dirty + remount `noatime,commit=600` | same | 10,551 ms | 10,529 ms | +0.2 % | 1, 0, 0 % | 15 | NO |
| x-thp-always: THP `always` | cold `go build ./cmd/gh` of cli/cli | 54,327 ms | 47,220 ms | +13.1 % | 13, 7, 14 % | 15 | MAYBE |
| x-thp-always: THP `always` | `cargo build` (debug) of ripgrep | 10,300 ms | 9,421 ms | +8.5 % | 8, 4, 10 % | 15 | MAYBE |
| x-thp-always: `always` + defrag `defer+madvise` | go / cargo | as above | 46,839 / 9,438 ms | +13.8 / +8.4 % | 14, 7, 13 % | 15 | MAYBE |
| x-zram-swappiness: vm.swappiness=1 | cold `go build` of cli/cli with 500 MB free memory | 52,083 ms | 51,300 ms | +1.5 % | -1, 0 % | 10 | NO |
| x-zram-swappiness: zram lz4 8 GiB | same | 52,083 ms | 51,848 ms | +0.5 % | -3, 0 % | 10 | NO |
| x-zlib-ng-toolcache: igzip as gzip | `tar -xzf` of the Go 1.27.4 and Node 22.23.5 archives | 2,288 ms | 914 ms | +60.1 % | 60, 60, 27 (arm) % | 15 | KEEP |
| x-zlib-ng-toolcache: igzip + zlib-ng (LD_PRELOAD) | `pip install` of 32 wheels | 2,690 ms | 1,959 ms | +27.2 % | 18, 18, 13 (arm) % | 15 | MAYBE |
| x-zlib-ng-toolcache: igzip + zlib-ng (LD_PRELOAD) | `git clone --no-local` of cli/cli (172 MB) | 2,176 ms | 1,932 ms | +11.2 % | 11, 12, 8 (arm) % | 15 | MAYBE |
| x-arm-runner: ubuntu-24.04-arm | cold `go build` of hugo (n-cpu-go pin) | 58,645 ms | 48,741 ms | +16.9 % | not paired | 15 | MAYBE |
| x-arm-runner: ubuntu-24.04-arm | `cargo build --release` of ripgrep (n-cpu-rust pin) | 21,546 ms | 22,040 ms | -2.3 % | not paired | 15 | NO |
| x-win-devdrive: Dev Drive (ReFS VHDX) | `npm ci` of nestjs/nest, warm cache | 17,967 ms | 24,989 ms | -39.1 % | -38, -13, -33 % | 15 | NO |
| x-win-devdrive: Dev Drive | `tar -xf` of 20,000 small files | 1,850 ms | 1,665 ms | +10.0 % | 11, -13, 10 % | 15 | NO |
| x-win-devdrive: Dev Drive | cold `go build ./cmd/gh` of cli/cli | 47,625 ms | 44,559 ms | +6.4 % | 10, 5, 3 % | 15 | NO |

All workloads are pinned: cli/cli 9171e63 (v2.106.1), gotify/server e6361ca (v3.1.1), hugo
e665d9e, ripgrep 669cb4c, nestjs/nest 1d4240e, zlib-ng 1273109 (2.3.3), Go and Node archives
with SHA-256 checks, pip packages with exact versions.

## Notes for each experiment

- **x-go-testcache-mtime (KEEP).** `go test` records the size and the modification time of
  the files that a test opens. After a new checkout, 38 of 267 packages of cli/cli run again
  in the off variant; with fixed times only 20 run again (229 against 247 cached). One
  `find -exec touch` takes 10 ms. Risk: a wrong cache hit when a file changes and keeps its
  size. Not measured: the variant with the time of the last commit, and other projects.
  pit feature: `pit undercut --stable-mtime` (Go preset), with a warning about the risk.
- **x-go-gc (NO).** Checked with `GODEBUG=gctrace=1` on one cold build: 210 to 216 GC cycles
  off, 791 to 821 with GOGC=400, 842 to 884 with the toolexec wrapper. The probable cause
  (not checked in the Go source): the compiler sets its own larger start heap only when
  GOGC is not set, so the variable removes that tuning.
  The peak RSS grows from 741 MB to 781 MB. No pit feature.
- **x-go-test-nodwarf (NO for -w; MAYBE for -vet=off).** The flags work: 8 debug sections
  off, 0 with `-w`, and no symbol table with `-s -w`; the test program falls from 29.8 MB to
  23.4 MB. The time does not change by more than 4 %. `-vet=off` saves 12.5 % of the build
  part. A full `go test ./...` took 57 to 76 s, so the build part is most of the test step.
  `-vet=off` removes a check; it is safe only when another job runs `go vet`. pit feature:
  an advice line, not a default.
- **x-go-cgo-linker (NO).** All test programs link with the external linker (`host link`
  in the `-ldflags=-v` output), also with `-race`. The `.comment` section shows LLD 18.1.3
  and mold 2.30.0. lld saves 7 to 8 %; mold saves 1 to 3 %. Not measured: a large cgo
  project, where the link part can be larger.
- **x-apt-lean (MAYBE).** The runner image already removes `/var/lib/man-db/auto-update`,
  so the man-db trigger runs but does no work; the install time changes by 2 to 6 % only.
  The gain is in `apt-get update`: 25 sources off, 14 with the Ubuntu sources only, and no
  `Post-Invoke-Success` hooks (6 off). The gain is 1 to 4 s for each update, and 0 % in
  job 1. Risk: a package from `microsoft-prod.list` is not found in the lean variant.
  pit feature: `pit apt update` (lean update for Ubuntu packages, opt-in).
- **x-writeback (NO).** The settings are active (`dirty_ratio=80`, `commit=600` in the
  mount options), and the disk writes during the workload fall by 97 %. The time does not
  change. The runner already mounts / with `nobarrier,commit=30,data=writeback`, and the
  workload stays below the 20 % dirty limit (1.2 to 1.5 GB dirty at the end).
- **x-thp-always (MAYBE).** Huge pages are in use only with `always`: 17,167
  `thp_fault_alloc` for one Go build (0 off), 460 MB AnonHugePages at the peak, and 0
  `compact_stall`. Go builds gain 7 to 14 %, cargo 4 to 10 %. Not measured: the loss for
  PostgreSQL or Redis, which `pit telemetry` already reports as a risk. The setting is for
  the whole host. pit feature: only an opt-in (`pit undercut --thp`), after a database test.
- **x-zram-swappiness (NO, 2 jobs).** With 500 MB free, the build swaps (70,000 to
  100,000 pages out) but does not get slower; zram makes more swap traffic and more memory
  stall (602 ms against 307 ms). Job 3 lost contact with its runner and was cancelled at
  the 40 min limit, with no log: a memory holder this large is not safe on a hosted
  runner. The runner default swap also changes from host to host (file, zram or none).
- **x-zlib-ng-toolcache (KEEP for igzip; MAYBE for zlib-ng).** `tar` runs the igzip shim
  (`execve` of `shim/gzip`); Python reports zlib `1.3.1.zlib-ng` with the preload, and git
  loads it. The sum of the three workloads falls from 7.0 s to 4.9 s on x64 (-31 %) and
  from 7.2 s to 6.1 s on arm64 (-16 %). The absolute gain is 1 to 2 s for each tool
  archive. igzip changes only the gzip program and is safe. A job-wide LD_PRELOAD of a
  different libz is a larger risk. pit feature: an igzip `gzip` shim in `pit undercut`;
  zlib-ng as an opt-in.
- **x-arm-runner (MAYBE, not paired).** The arm64 runner builds hugo in 46 to 50 s. The
  x64 runner needs 51 s on the AWS Xeon 6975P host, 59 s on EPYC 9V74 and 78 s on EPYC
  7763, so the gain is 4 % to 38 % and depends on the x64 host that the job gets. The
  ripgrep release build has no gain. Not measured: the queue time of the two labels.
  pit feature: a `pit telemetry` advice row, no host change.
- **x-win-devdrive (NO).** The Dev Drive works (`fsutil devdrv query`: trusted developer
  volume, ReFS) and costs 4.8 to 5.0 s to make. WdFilter stays attached to the Dev Drive
  (FsDepends and bfs do not). `npm ci` is 13 to 38 % slower with the npm cache and the
  project on the Dev Drive; `go build` gains 3 to 10 %. Not measured: the Dev Drive for
  the Go cache only.

## Limits

- n = 15 for each variant (5 rounds x 3 jobs), except x-zram-swappiness (n = 10, one job
  lost) and the Dev Drive setup time (n = 3).
- The memory pressure in x-zram-swappiness is synthetic (a process that holds memory); the
  build is real.
- x-arm-runner compares jobs on different machines, not variants in one job.
- The x-go-test-nodwarf and x-go-cgo-linker metrics are the build part of `go test`
  (`-run '^$'`), not the test bodies.
- The Linux hosts were mixed (Azure and AWS) and the speed of one host differed by up to
  50 % from another, so compare the per-job gains, not the medians of different jobs.
