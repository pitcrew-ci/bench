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

## Results

Bench run id: 47412630087 (5 rounds, 3 jobs for each label, 11 jobs, all successful). Each
median uses n = 15 for each variant (3 jobs x 5 rounds). The runner images are not the same
over time, so the numbers are valid for this run only.

| Check | Label | Median off | Median filter | n | Verdict |
| --- | --- | --- | --- | --- | --- |
| K10a go test | ubuntu-24.04 | 425 ms | 122 ms (-71.3 %) | 15 | SHIP |
| K10a go test | ubuntu-24.04-arm | 1081 ms | 151 ms (-86.0 %) | 15 | SHIP |
| K10b go build | ubuntu-24.04 | 34820 ms | 35091 ms (+0.8 %) | 15 | SHIP |
| K10b go build | ubuntu-24.04-arm | 35073 ms | 34065 ms (-2.9 %) | 15 | SHIP |
| K10b npm ci | ubuntu-24.04 | 8107 ms | 8144 ms (+0.5 %) | 15 | SHIP |
| K10b npm ci | ubuntu-24.04-arm | 23706 ms | 23428 ms (-1.2 %) | 15 | SHIP |
| K11 docker | ubuntu-22.04, ubuntu-24.04, ubuntu-24.04-arm | server and client 28.0.4 | not applicable | 1 for each label | SHIP |

K10c (3 jobs for each label, run 47412630087):

| Label | git | Browser | sudo, root mode | sudo, no_new_privs mode | Verdict |
| --- | --- | --- | --- | --- | --- |
| ubuntu-24.04 | exit 0 (3 of 3) | Chrome 158 with its sandbox, exit 0 (3 of 3) | exit 0 | exit 1 | SHIP in root mode |
| ubuntu-24.04-arm | exit 0 (3 of 3) | Firefox, exit 0 (3 of 3) | exit 0 | exit 1 | MAYBE |

Limits:

- In `no_new_privs` mode, `sudo` refuses to run. It prints: `The "no new privileges" flag is
  set, which prevents sudo from running as root.` The wrapper must not set `no_new_privs`
  when the command needs `sudo`. Use the root mode in that case.
- The label ubuntu-24.04-arm has no Chrome or Chromium. The check used Firefox. Firefox printed
  `CanCreateUserNamespace() unshare(CLONE_NEWPID): EPERM` on that label, so its sandbox did
  not run in full. The result for a Chrome sandbox on arm is not measured.
- The K10a test makes 2,000 fsync calls. A real test suite has fewer. The gain on a real suite
  is not measured here.
- The filter makes the sync calls return 0 with no work. It gives no durability. Use it only
  for a disposable build.
- K11 has one measurement for each label, so no median applies.
