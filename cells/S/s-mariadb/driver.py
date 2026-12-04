# SPDX-License-Identifier: Apache-2.0
"""Driver of a MySQL protocol cell: database create and drop, single-row commits, truncate."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import pymysql  # noqa: E402
import svc  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 2700)
ROWS = svc.env_int("BENCH_S_ROWS", 40)


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    conn = svc.retry(lambda: pymysql.connect(host="127.0.0.1", port=number, user="root", password="", autocommit=True))
    cur = conn.cursor()

    def case(i):
        db = "bench_%d" % i
        cur.execute("CREATE DATABASE %s" % db)
        for t in range(3):
            cur.execute("CREATE TABLE %s.t%d (id INT AUTO_INCREMENT PRIMARY KEY, v VARCHAR(40)) ENGINE=InnoDB" % (db, t))
            cur.execute("CREATE INDEX i%d ON %s.t%d (v)" % (t, db, t))
        for r in range(ROWS):
            cur.execute("INSERT INTO %s.t0 (v) VALUES ('row-%d')" % (db, r))
        cur.execute("TRUNCATE %s.t0" % db)
        cur.execute("DROP DATABASE %s" % db)

    sys.exit(svc.run_cases(CASES, case))


main()
