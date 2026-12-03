# d-tc-java

Testcontainers for Java (JUnit 5, Maven), PostgreSQL and MySQL with plain
JDBC. The tests are our own. The variant `preset-code` reads
`BENCH_PRESET_JSON` and applies the command, the environment and the tmpfs
of the pit preset with `withCommand`, `withEnv` and `withTmpFs`. It also
checks the command with `docker inspect`.

The `prepare.sh` hook downloads the dependencies. The run uses `mvn -o`.

Default command of the modules: not checked against the module source in
this version. Check it before you publish a number.
