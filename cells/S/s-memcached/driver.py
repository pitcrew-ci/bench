# SPDX-License-Identifier: Apache-2.0
"""Driver of s-memcached: sets and gets. Memcached has no disk, so this cell is a negative control."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import svc  # noqa: E402
from pymemcache.client.base import Client  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 300)
KEYS = svc.env_int("BENCH_S_KEYS", 500)


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    client = Client(("127.0.0.1", number), connect_timeout=10, timeout=10)
    svc.retry(client.version)

    def case(i):
        for k in range(KEYS):
            client.set("k%d" % k, "value-%d-%d" % (i, k))
        for k in range(KEYS):
            if client.get("k%d" % k) != ("value-%d-%d" % (i, k)).encode():
                raise RuntimeError("wrong value for key %d" % k)
        client.flush_all()

    sys.exit(svc.run_cases(CASES, case))


main()
