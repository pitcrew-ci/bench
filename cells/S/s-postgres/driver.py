# SPDX-License-Identifier: Apache-2.0
"""Driver of s-postgres: schema create and drop, single-row commits, truncate."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import psycopg  # noqa: E402
import svc  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 2100)
ROWS = svc.env_int("BENCH_S_ROWS", 40)


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    dsn = "host=127.0.0.1 port=%d user=postgres password=postgres dbname=postgres" % number
    conn = svc.retry(lambda: psycopg.connect(dsn, autocommit=True))

    def case(i):
        schema = "bench_%d" % i
        conn.execute("CREATE SCHEMA %s" % schema)
        for t in range(3):
            conn.execute("CREATE TABLE %s.t%d (id serial PRIMARY KEY, v text)" % (schema, t))
            conn.execute("CREATE INDEX ON %s.t%d (v)" % (schema, t))
        for r in range(ROWS):
            conn.execute("INSERT INTO %s.t0 (v) VALUES ('row-%d')" % (schema, r))
        conn.execute("TRUNCATE %s.t0" % schema)
        conn.execute("DROP SCHEMA %s CASCADE" % schema)

    sys.exit(svc.run_cases(CASES, case))


main()
