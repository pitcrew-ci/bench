# SPDX-License-Identifier: Apache-2.0
"""Driver of s-cassandra: single-row inserts, one at a time, with consistency ONE."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import svc  # noqa: E402
from cassandra.cluster import Cluster  # noqa: E402
from cassandra.io.asyncioreactor import AsyncioConnection  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 100)
ROWS = svc.env_int("BENCH_S_ROWS", 100)


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    # The asyncio reactor works on all Python versions. asyncore is gone since Python 3.12.
    cluster = Cluster(["127.0.0.1"], port=number, connection_class=AsyncioConnection, connect_timeout=30)
    session = svc.retry(cluster.connect)
    # A new node can need some seconds for its first write (it creates commit log files).
    session.default_timeout = 60
    session.execute(
        "CREATE KEYSPACE IF NOT EXISTS bench WITH replication = {'class': 'SimpleStrategy', 'replication_factor': 1}"
    )
    session.set_keyspace("bench")
    session.execute("CREATE TABLE IF NOT EXISTS t (id int, seq int, v text, PRIMARY KEY (id, seq))")
    insert = session.prepare("INSERT INTO t (id, seq, v) VALUES (?, ?, ?)")
    delete = session.prepare("DELETE FROM t WHERE id = ?")

    def case(i):
        for r in range(ROWS):
            session.execute(insert, (i, r, "row-%d" % r))
        # A delete of the partition keeps a second run of the cell idempotent.
        session.execute(delete, (i,))

    code = svc.run_cases(CASES, case)
    cluster.shutdown()
    sys.exit(code)


main()
