# SPDX-License-Identifier: Apache-2.0
"""Workload of n-in-memory: SQLite in memory with one commit for each insert."""
import os
import sqlite3
import sys

INSERTS = int(os.environ.get("BENCH_MEM_INSERTS", "1000000"))
RESULT = os.path.join(os.environ["BENCH_RUN_DIR"], "count.txt")


def run():
    con = sqlite3.connect(":memory:", isolation_level=None)
    con.execute("PRAGMA synchronous=FULL")
    con.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
    for i in range(INSERTS):
        con.execute("INSERT INTO t (v) VALUES (?)", ("row-%d" % i,))
    count = con.execute("SELECT count(*) FROM t").fetchone()[0]
    with open(RESULT, "w", encoding="utf-8") as handle:
        handle.write(str(count))


def verify():
    with open(RESULT, encoding="utf-8") as handle:
        return 0 if int(handle.read()) == INSERTS else 1


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run()
    else:
        sys.exit(verify())
