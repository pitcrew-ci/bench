# Upstream projects

Each cell of suite R clones one upstream project at a pinned commit. The
bench does not copy or patch upstream code. The date of each check is
2026-12-03. The state `ready` means that the cell has files and a workflow job and was
not part of the qualification gate. The state `qualified` means that the cell
passed the gate on a GitHub-hosted runner on 2026-12-04: 10 `off` runs, all
ok, and a run time inside the window of 60 s to 480 s. The state
`qualified, short` means that all runs were ok and the run time is below
the window. The reason is in the Notes below.

| Cell | Project | Pin | SPDX license | Checked | State |
| --- | --- | --- | --- | --- | --- |
| `r-rails` | `rails/rails` | `403b5c9172106173de2764e5c0d4d67c494b5c1e` | MIT | 2026-12-03 | qualified |
| `r-wagtail` | `wagtail/wagtail` | `bf14d6cb3fecb54a67d0602a8942f2e044b3c71b` | BSD-3-Clause | 2026-12-03 | qualified |
| `r-gorm` | `go-gorm/gorm` | `ead4e04ba7c6a49654649131e587133b1d9f3eca` | MIT | 2026-12-03 | qualified, short |
| `r-keystone` | `keystonejs/keystone` | `805ac0892b4547d5221b0ecfd6137744c79ff1de` | MIT | 2026-12-03 | qualified |
| `r-spring` | `spring-projects/spring-data-relational` | `10365de3fe505f63f9df00ddf3c7d5dfc39f0170` | Apache-2.0 | 2026-12-03 | qualified, short |
| `r-laravel` | `laravel/framework` | `1b57d01aa866b042a75683bd9ef3517008c632fc` | MIT | 2026-12-03 | qualified |
| `r-sqlalchemy` | `sqlalchemy/sqlalchemy` | `3aeaa68b50c695ea57644758df5c99f8ca027dd9` | MIT | 2026-12-03 | qualified |
| `r-nest-install` | `nestjs/nest` | `1d4240ead2bfd5535ed7b16c62303db80cc0eeaa` | MIT | 2026-12-03 | qualified, short |
| `n-cpu-go` | `gohugoio/hugo` | `e665d9eef946c8e6cd67356efff6013a3bb750b7` | Apache-2.0 | 2026-12-03 | ready |
| `n-cpu-rust` | `BurntSushi/ripgrep` | `669cb4c755db20b26c3af3d923c042ae224c7496` | MIT | 2026-12-03 | ready |
| `t2-cpython-tests` | `sqlalchemy/sqlalchemy` | `3aeaa68b50c695ea57644758df5c99f8ca027dd9` | MIT | 2026-12-03 | ready |
| `t4-go-cold` | `go-gorm/gorm` | `ead4e04ba7c6a49654649131e587133b1d9f3eca` | MIT | 2026-12-03 | ready |
| `t4-go-warm` | `go-gorm/gorm` | `ead4e04ba7c6a49654649131e587133b1d9f3eca` | MIT | 2026-12-03 | ready |
| `t5-linker` | `BurntSushi/ripgrep` | `669cb4c755db20b26c3af3d923c042ae224c7496` | MIT | 2026-12-03 | ready |

## Fallbacks

A cell that fails the gate uses its fallback.

| Cell | Fallback | Pin | SPDX license | Checked | State |
| --- | --- | --- | --- | --- | --- |
| `r-wagtail` | `netbox-community/netbox` | `c0df1709254945658ed3594c3d4d9181a6e9a684` | Apache-2.0 | 2026-12-03 | ready |
| `r-gorm` | `riverqueue/river` | `1f19003d1b65e32206f18bd73b222d61b1773972` | MPL-2.0 | 2026-12-03 | ready |
| `r-keystone` | `sequelize/sequelize` | `6f4cca6a74639b5d057f3823359489b52902191e` | MIT | 2026-12-03 | ready |
| `r-spring` | `spring-projects/spring-petclinic` | `1a87d2987d2cb7bd4247859db286b068cad1c40c` | Apache-2.0 | 2026-12-03 | ready |

The cells `r-rails`, `r-laravel`, `r-sqlalchemy` and `r-nest-install`
have no fallback. The bench removes such a cell if it fails the gate.
At least five cells must pass.

The project `BurntSushi/ripgrep` has the license `Unlicense OR MIT`. The cell uses the MIT option.

## License allow list

MIT, BSD-2-Clause, BSD-3-Clause, Apache-2.0, ISC, PostgreSQL and
MPL-2.0.

## Notes on the gate

- `r-nest-install` takes about 10 s (install and build). It is far below the window by design. It is the "no clear difference" row of the limits page.
- `r-spring` takes about the lower end of the window. The runs vary around the 60 s limit.
- `r-gorm` runs about 2 s below the 60 s limit. The run time differs by a factor of 2.4 between two runners, so the bench keeps the cell. The test `TestInvalidCachedPlanSimpleProtocol` is skipped, because it connects to a fixed port.
- `r-rails` runs the top level test files and the association test files of `activerecord`. `r-sqlalchemy` runs the PostgreSQL dialect, SQL, engine and base tests, without the two-phase commit tests.
- `r-keystone` can fail two tests of the pit variant. They read related rows with no ORDER BY. See the README of the cell.

## Suite P

Suite P runs two jobs of each project in one workflow run: the standard
job and the pit job. Both jobs check out the same commit. The pins are the
pins of the suite R cells for the same projects. The date of each check is
2026-12-06. The state `ready` means that the workflow exists and the
smoke run of the suite did not run yet.

| Pair | Project | Pin | SPDX license | Checked | State |
| --- | --- | --- | --- | --- | --- |
| `go` | `go-gorm/gorm` | `ead4e04ba7c6a49654649131e587133b1d9f3eca` | MIT | 2026-12-06 | ready |
| `node` | `nestjs/nest` | `1d4240ead2bfd5535ed7b16c62303db80cc0eeaa` | MIT | 2026-12-06 | ready |
| `python` | `sqlalchemy/sqlalchemy` | `3aeaa68b50c695ea57644758df5c99f8ca027dd9` | MIT | 2026-12-06 | ready |
| `jvm` | `spring-projects/spring-data-relational` | `10365de3fe505f63f9df00ddf3c7d5dfc39f0170` | Apache-2.0 | 2026-12-06 | ready |
| `pg` | `wagtail/wagtail` | `bf14d6cb3fecb54a67d0602a8942f2e044b3c71b` | BSD-3-Clause | 2026-12-06 | ready |

## Suite P experiments

An experiment pair `pair-x-<id>.yml` of suite P can use a project that is
not one of the five pairs. The pin of each row is in the file of the pair.
The date of each check is 2026-12-10. The project `BurntSushi/ripgrep` has
the license `Unlicense OR MIT`. The pair uses the MIT option.

| Experiment | Project | Pin | SPDX license | Checked | State |
| --- | --- | --- | --- | --- | --- |
| `i1-apt` | `tauri-apps/tauri` | `d44c1e4440a2ba216beeeae1e67b9ace241ba6f6` | Apache-2.0 | 2026-12-10 | ready |
| `i2-postinstall` | `cypress-io/cypress-realworld-app` | `0729f68ac220f7cda4ad09c5693dba11d7c532c6` | MIT | 2026-12-10 | ready |
| `i4-rust-env` | `BurntSushi/ripgrep` | `669cb4c755db20b26c3af3d923c042ae224c7496` | MIT | 2026-12-10 | ready |
| `i10-eslint` | `cypress-io/cypress-realworld-app` | `0729f68ac220f7cda4ad09c5693dba11d7c532c6` | MIT | 2026-12-10 | ready |
| `i3-cache-pr` | `BurntSushi/ripgrep` | `669cb4c755db20b26c3af3d923c042ae224c7496` | MIT | 2026-12-11 | ready |
| `i14-testcontainers` | `spring-projects/spring-petclinic` | `1a87d2987d2cb7bd4247859db286b068cad1c40c` | Apache-2.0 | 2026-12-11 | ready |
| `p1-xdist-auto` | `sqlalchemy/sqlalchemy` | `3aeaa68b50c695ea57644758df5c99f8ca027dd9` | MIT | 2026-12-18 | ready |
| `p2-mypy-workers` | `python/mypy` | `ad02a35e623d105ab7340f75558716bc09f8242e` | MIT | 2026-12-18 | ready |
| `p4-pg-template` | `saleor/saleor` | `b53cd6818e1bfa31037f27285a248bd89aa1dd06` | BSD-3-Clause | 2026-12-18 | ready |
| `p7-uv-python` | `sqlalchemy/sqlalchemy` | `3aeaa68b50c695ea57644758df5c99f8ca027dd9` | MIT | 2026-12-18 | ready |
| `t1-tsc7` | `microsoft/playwright` | `0fe3c1fd5fc8f8e6a59ec552587e8a70c10d609c` | Apache-2.0 | 2026-12-18 | ready |
| `t3-jest-v8` | `apache/superset` | `73f159dc19955307a34b50bd88db6fa289247b6f` | Apache-2.0 | 2026-12-18 | ready |
| `t4-jest-workers` | `apache/superset` | `73f159dc19955307a34b50bd88db6fa289247b6f` | Apache-2.0 | 2026-12-18 | ready |
| `t6-oxlint` | `vuejs/core` | `c38f697f17840716c2ce6cdaba26ed7853b1c1e3` | MIT | 2026-12-18 | ready |

The pair `i1-apt` uses the list of apt packages of the CI of the project
(`webkit2gtk-4.1` and `libayatana-appindicator3-dev`). The pairs `i2-postinstall`
and `i10-eslint` use the same pin of one project. The pair `i10-eslint`
installs without the Cypress binary on both sides, so that only the lint step differs.

Note on the Node version of `i2-postinstall` and `i10-eslint`: the project
`cypress-io/cypress-realworld-app` sets the engine range `^22.0.0 || ^24.0.0`
in `package.json`, and `yarn install` fails on Node 26. The two pairs use the
fallback of the plan: the latest Node 24 release (24.24.0 on 2026-12-10), the
same exact version on both sides. The standard side of `i2-postinstall` also
caches the Cypress binary (`~/.cache/Cypress`), because the CI of the project
keeps the binary between its jobs. All other experiment pairs also name the
exact version of their tool on both sides, so that the two sides never resolve
to different patch versions.

The pair `i3-cache-pr` uses the same ripgrep pin as `i4-rust-env`. The pair
`i14-testcontainers` uses a project whose test class `MySqlIntegrationTests`
starts a MySQL container with Testcontainers. The pair `i9-compress` has no
upstream project: it makes 8 files of random data, compressed with zstd, in
the job. It has no row in the table.

The pairs of round 2 are `p1-xdist-auto`, `p2-mypy-workers`, `p4-pg-template`,
`p7-uv-python`, `t1-tsc7`, `t3-jest-v8`, `t4-jest-workers` and `t6-oxlint`. The pairs
`p1-xdist-auto` and `p7-uv-python` use the same sqlalchemy pin as the pair `python`.
The pairs `t3-jest-v8` and `t4-jest-workers` use the same superset pin and the
directory `superset-frontend`. The pair `p4-pg-template` runs the tests of
`saleor/checkout` and `saleor/warehouse` with the tool `pit garage pg-template` of
pit 0.4.5. Each pair pins the exact version of each tool in its workflow file.
