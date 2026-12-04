# SPDX-License-Identifier: Apache-2.0
"""Driver of s-mssql: a table and single-row commits (autocommit), one log flush for each row."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import pytds  # noqa: E402
import svc  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 20)
ROWS = svc.env_int("BENCH_S_ROWS", 100)
PASSWORD = "Bench-Pass-1234"  # a password for a test container, not a secret


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number, seconds=240)

    def connect(database):
        return pytds.connect(
            server="127.0.0.1", port=number, user="sa", password=PASSWORD, database=database, autocommit=True, timeout=60
        )

    master = svc.retry(lambda: connect("master"), seconds=240)
    cur = master.cursor()
    cur.execute("IF DB_ID('bench') IS NULL CREATE DATABASE bench")
    master.close()
    conn = connect("bench")
    cur = conn.cursor()

    def case(i):
        table = "bench_%d" % i
        cur.execute("IF OBJECT_ID('%s') IS NOT NULL DROP TABLE %s" % (table, table))
        cur.execute("CREATE TABLE %s (id INT PRIMARY KEY, v VARCHAR(40))" % table)
        for r in range(ROWS):
            cur.execute("INSERT INTO %s VALUES (%%s, %%s)" % table, (r, "row-%d" % r))
        cur.execute("DROP TABLE %s" % table)

    sys.exit(svc.run_cases(CASES, case))


main()
