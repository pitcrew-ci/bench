# Seccomp exec checks (X6)

These checks measure a pure Go prototype of a command wrapper. The wrapper installs a seccomp
filter and then runs a command. The filter makes six sync calls return 0 with no work:
`fsync`, `fdatasync`, `syncfs`, `sync`, `sync_file_range` and `msync`. All other calls are as
before. The wrapper sets `no_new_privs` when the kernel needs it. The code is in `proto/`. It
uses only the kernel interface and `golang.org/x/sys/unix`.

The workflow is `experiments-seccomp-exec.yml`. The checks run on `ubuntu-24.04` and
`ubuntu-24.04-arm`. Each job runs the variants in turns (off, filter, then filter, off).

| Check | Content | Pass rule |
| --- | --- | --- |
| K10a | `go test` of a package with 2,000 x (write 4 KiB and fsync); the filter wraps the test binary | The median time falls by 50 % or more on each label. `fsync(-1)` returns 0 in a child and in a grandchild |
| K10b | A cold `go build` and an `npm ci` of two pinned public projects | The median time with the filter is at most 3 % above the time without it |
| K10c | `git commit` and `git fsck`; a headless browser with its own sandbox; `sudo true` in two modes; the SPEC_ALLOW state | git and the browser exit with 0. `sudo` in the root mode exits with 0. The text of `sudo` in the mode `no_new_privs` is a record |
| K11 | `docker version` on `ubuntu-22.04`, `ubuntu-24.04` and `ubuntu-24.04-arm` | Each version is recorded and is 25.0 or later |

Aggregate the result files of the jobs with:

```sh
python3 experiments/seccomp-exec/aggregate.py results/*/x6-results.txt
```

Results: not yet written.
