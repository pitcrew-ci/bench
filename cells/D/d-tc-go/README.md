# d-tc-go

Testcontainers for Go with the PostgreSQL and MySQL modules. The tests are
our own. The variant `preset-code` reads `BENCH_PRESET_JSON` and applies the
command, the environment and the tmpfs of the pit preset with
`WithCmd`, `WithEnv` and `WithTmpfs`. It also checks the command with
`docker inspect`.

Default command of the modules: not checked against the module source in
this version. The result of the `off` variant shows the effect of the
default. Check the module source before you publish a number.
