# Docker experiments (X1)

These experiments measure changes to Docker and to the runner that can make CI jobs faster.
They measure only. pit gets a feature only when a change gives a gain of 10 % or more on a
realistic workload and is safe on a runner that is used for one job only.

Start the workflow `experiments-docker.yml` by hand. Each job runs the variants in turns
(off, variant, off, variant ...), 5 rounds for each job, 3 jobs for each experiment.
The runners were ubuntu-24.04 (4 vCPU, 16 GB, Docker 28.0.4, overlay2) and windows-2025.
The hosts were mixed (Azure and AWS kernels), so the results compare variants inside one job.

Runs: 47286913485 (all experiments), 47288988780 (Windows), 47293266165 (seccomp disk
writes, apt-build install time).

| Experiment | Result (median) | Verdict |
|---|---|---|
| x-seccomp-nosync: a seccomp profile that makes fsync, fdatasync, syncfs, sync, sync_file_range and msync return 0 | postgres +37 % tps, pgbench -i -60 %; sqlite on musl -81 %; Go raw fsync -99 %; host `go test` in a seccomp wrapper -64 %; disk writes fall to about 0 | Worth a feature |
| x-ready: health start-interval 200 ms | postgres time to healthy 30.2 s to 0.87 s; redis to 0.36 s | Worth a feature |
| x-pull: containerd image store | -23 % in total; -30 to -35 % on Azure hosts, +9 % on the AWS host | Maybe |
| x-pull: max-concurrent-downloads 10, mirror.gcr.io, pigz | -1 %, +2 %, no change (Docker already uses unpigz) | No |
| x-dataroot-tmpfs: Docker data-root on tmpfs | pull -2 %, build no gain, uses about 2.7 GB RAM | No |
| x-apt-build: force-unsafe-io in docker build | 0 % | No |
| x-ready: userland-proxy off | run and rm 9 % slower | No |
| x-windows-defender: exclusions or real-time monitoring off | below 2 %; the runner already excludes C:\ and D:\ | No |

## Limits of the seccomp profile

- The profile does not stop writes that are synchronous by other means: files opened with
  O_SYNC, O_DSYNC or O_DIRECT, and writes with RWF_SYNC or RWF_DSYNC.
- The default Docker 28.0.4 profile blocks io_uring. This was read from the profile, not
  measured on a runner.
- The risk: data that is not yet written back is lost when the kernel or the VM crashes,
  and fsync errors (EIO) are hidden. A runner that is used for one job only does not keep
  that data.

Not measured: whether mirror.gcr.io served the image layers.

# Gate checks (X2)

The workflow `experiments-gates.yml` runs the bench checks K1, K2, K3, K5, K8 (container
part) and K9 of the pit design for the health start-interval and the seccomp no-sync filter.
Start it by hand. The input `checks` selects the checks. Run: 47308322077 (5 rounds, 3 jobs
for each check and label, 5 K1 jobs for each preset, variant and label). The runners were
ubuntu-24.04 and ubuntu-24.04-arm (4 vCPU, Docker 28.0.4, API 1.48, Compose 2.38.2).

| Check | Script | What it measures |
|---|---|---|
| K1 | `k1-probe.sh`, `k1-collect.py` | The step "Initialize containers" of a job with one `services:` entry: the present pit options, the new options and a 10 s interval. `k1-collect.py` reads the times from the job logs. |
| K2 | `k2-ready-presets.sh` | Time to healthy and health probes for each preset, with the pit health commands; the time of a failed start |
| K3 | `k3-pg-race.sh` | `pg_isready` with and without `-h 127.0.0.1` at 200 ms: is the first query after "healthy" refused? |
| K5 | `k5-seccomp-presets.sh` | Each preset: plain image, pit preset, preset with the no-sync profile; Compose with the profile variable not set |
| K8 | `x-seccomp-pg.sh`, `x-seccomp-small.sh` | The X1 container workloads on ubuntu-24.04-arm |
| K9 | `k9-limits.sh`, `golimits/` | Which write methods pass the no-sync filter, in a container and on the host |

Main results (medians):

- K1: the runner checks the service health after about 2 s, 6 s, 14 s and 30 s. A service
  that is healthy before 2 s gets no gain: postgres, redis and valkey wait 2.03 s with both
  option sets. mongodb waits 2.0 s in place of 6.0 to 6.3 s. mysql on x64 waits 5.7 s in
  place of 13.6 s. The other presets show no gain above the noise.
- K3: on ubuntu-24.04-arm, 56 of 60 first queries were refused with `pg_isready` on the Unix
  socket, and 0 of 60 with `-h 127.0.0.1`. On ubuntu-24.04: 0 of 60 for both.
- K5: the presets for postgres, mysql, mariadb, mongodb, redis and valkey already remove the
  sync cost; the profile adds no gain. elasticsearch and opensearch: 300 single-document
  writes are 6 to 13 % faster with the profile.
- K9: the filter stops fsync, fdatasync, syncfs, msync and sync_file_range. It does not stop
  O_SYNC, O_DSYNC, RWF_SYNC, RWF_DSYNC or O_DIRECT. io_uring fsync passes the host filter;
  in a container the default profile refuses io_uring_setup (EPERM).
