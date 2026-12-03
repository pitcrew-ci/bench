# Upstream projects

Each cell of suite R clones one upstream project at a pinned commit. The
bench does not copy or patch upstream code. The date of each check is
2026-12-03. The state `ready` means that the cell has files and a workflow job.
The cell did not pass the qualification gate yet. No hook was tested
on a local host.

| Cell | Project | Pin | SPDX license | Checked | State |
| --- | --- | --- | --- | --- | --- |
| `r-rails` | `rails/rails` | `403b5c9172106173de2764e5c0d4d67c494b5c1e` | MIT | 2026-12-03 | ready |
| `r-wagtail` | `wagtail/wagtail` | `bf14d6cb3fecb54a67d0602a8942f2e044b3c71b` | BSD-3-Clause | 2026-12-03 | ready |
| `r-gorm` | `go-gorm/gorm` | `ead4e04ba7c6a49654649131e587133b1d9f3eca` | MIT | 2026-12-03 | ready |
| `r-keystone` | `keystonejs/keystone` | `805ac0892b4547d5221b0ecfd6137744c79ff1de` | MIT | 2026-12-03 | ready |
| `r-spring` | `spring-projects/spring-data-relational` | `10365de3fe505f63f9df00ddf3c7d5dfc39f0170` | Apache-2.0 | 2026-12-03 | ready |
| `r-laravel` | `laravel/framework` | `1b57d01aa866b042a75683bd9ef3517008c632fc` | MIT | 2026-12-03 | ready |
| `r-sqlalchemy` | `sqlalchemy/sqlalchemy` | `3aeaa68b50c695ea57644758df5c99f8ca027dd9` | MIT | 2026-12-03 | ready |
| `r-nest-install` | `nestjs/nest` | `1d4240ead2bfd5535ed7b16c62303db80cc0eeaa` | MIT | 2026-12-03 | ready |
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
