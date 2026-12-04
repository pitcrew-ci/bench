# SPDX-License-Identifier: Apache-2.0
"""Workload of m-sqlite-fullfsync: autocommit inserts with synchronous=FULL and fullfsync=ON.

With fullfsync=ON, SQLite on macOS calls fcntl F_FULLFSYNC for each commit.
"""
import os
import sqlite3
import sys

INSERTS = int(os.environ.get("BENCH_SQLITE_INSERTS", "2000"))
PATH = os.path.join(os.environ["BENCH_RUN_DIR"], "bench.db")


def run():
    # isolation_level=None gives autocommit: one commit for each insert.
    con = sqlite3.connect(PATH, isolation_level=None)
    con.execute("PRAGMA synchronous=FULL")
    con.execute("PRAGMA fullfsync=ON")
    con.execute("PRAGMA journal_mode=DELETE")
    con.execute("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)")
    for i in range(INSERTS):
        con.execute("INSERT INTO t (v) VALUES (?)", ("row-%d" % i,))
    con.close()


def verify():
    con = sqlite3.connect(PATH)
    count = con.execute("SELECT count(*) FROM t").fetchone()[0]
    con.close()
    if count != INSERTS:
        print("row count %d, expected %d" % (count, INSERTS), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run()
    else:
        sys.exit(verify())
