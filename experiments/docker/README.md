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
