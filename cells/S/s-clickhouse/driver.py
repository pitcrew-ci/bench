# SPDX-License-Identifier: Apache-2.0
"""Driver of s-clickhouse: a table and many small inserts, each insert a data part.

The driver uses the HTTP interface and the Python standard library.
"""
import http.client
import os
import sys
import urllib.parse

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import svc  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 240)
ROWS = svc.env_int("BENCH_S_ROWS", 60)
# Each insert writes its own part. Asynchronous inserts would collect rows in memory.
SETTINGS = urllib.parse.urlencode({"async_insert": "0"})


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    conn = http.client.HTTPConnection("127.0.0.1", number, timeout=60)

    def query(text):
        conn.request("POST", "/?" + SETTINGS, text.encode())
        response = conn.getresponse()
        data = response.read()
        if response.status != 200:
            raise RuntimeError("HTTP %d: %s" % (response.status, data[:200]))
        return data

    svc.retry(lambda: query("SELECT 1"))

    def case(i):
        table = "bench_%d" % i
        query("CREATE TABLE %s (id UInt32, v String) ENGINE = MergeTree ORDER BY id" % table)
        for r in range(ROWS):
            query("INSERT INTO %s VALUES (%d, 'row-%d')" % (table, r, r))
        count = int(query("SELECT count() FROM %s" % table))
        if count != ROWS:
            raise RuntimeError("table has %d rows, expected %d" % (count, ROWS))
        query("DROP TABLE %s SYNC" % table)

    sys.exit(svc.run_cases(CASES, case))


main()
