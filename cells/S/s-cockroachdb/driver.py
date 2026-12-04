# SPDX-License-Identifier: Apache-2.0
"""Driver of s-cockroachdb: a table and single-row commits, one transaction for each row."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import psycopg  # noqa: E402
import svc  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 160)
ROWS = svc.env_int("BENCH_S_ROWS", 100)


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    conninfo = "host=127.0.0.1 port=%d user=root dbname=defaultdb sslmode=disable" % number
    conn = svc.retry(lambda: psycopg.connect(conninfo, autocommit=True))

    def case(i):
        table = "bench_%d" % i
        conn.execute("CREATE TABLE %s (id INT PRIMARY KEY, v TEXT)" % table)
        for r in range(ROWS):
            conn.execute("INSERT INTO %s VALUES (%%s, %%s)" % table, (r, "row-%d" % r))
        conn.execute("DROP TABLE %s" % table)

    sys.exit(svc.run_cases(CASES, case))


main()
