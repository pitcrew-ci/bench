# SPDX-License-Identifier: Apache-2.0
"""Driver of a search cell: index create, small writes, refresh, delete.

The preset variant uses the index settings of the pit preset notes:
translog.durability async, zero replicas, refresh interval -1.
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import svc  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 480)
DOCS = svc.env_int("BENCH_S_DOCS", 20)


def call(base, method, path, body=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read() or b"{}")


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    base = "http://127.0.0.1:%d" % number
    svc.retry(lambda: call(base, "GET", "/_cluster/health?wait_for_status=yellow&timeout=30s"))
    if os.environ["BENCH_VARIANT"] == "preset":
        settings = {"number_of_shards": 1, "number_of_replicas": 0, "refresh_interval": "-1", "translog.durability": "async"}
    else:
        settings = {"number_of_shards": 1, "number_of_replicas": 0}

    def case(i):
        index = "bench-%d" % i
        call(base, "PUT", "/" + index, {"settings": {"index": settings}})
        for d in range(DOCS):
            call(base, "PUT", "/%s/_doc/%d" % (index, d), {"n": d, "v": "doc-%d" % d})
        call(base, "POST", "/%s/_refresh" % index)
        call(base, "DELETE", "/" + index)

    sys.exit(svc.run_cases(CASES, case))


main()
