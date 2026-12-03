The variant `off` uses the CPython of `actions/setup-python`. The variant `custom` uses the CPython that the workflow builds with `--enable-optimizations --with-lto`.
The path of the custom prefix is in `BENCH_PY_CUSTOM`. Both venvs install the same package versions. The tests are `test/base` and `test/sql` of the project.
