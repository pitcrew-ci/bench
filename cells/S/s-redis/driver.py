# SPDX-License-Identifier: Apache-2.0
"""Driver of a Redis protocol cell: sets, lists and a flush in each case."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import redis  # noqa: E402
import svc  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 2800)
COMMANDS = svc.env_int("BENCH_S_COMMANDS", 200)


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    client = redis.Redis(host="127.0.0.1", port=number)
    svc.retry(client.ping)

    def case(i):
        for c in range(COMMANDS):
            kind = c % 3
            if kind == 0:
                client.set("k%d" % c, "v%d" % c)
            elif kind == 1:
                client.lpush("l%d" % (c % 10), "x%d" % c)
            else:
                client.incr("n%d" % (c % 10))
        client.flushdb()

    sys.exit(svc.run_cases(CASES, case))


main()
