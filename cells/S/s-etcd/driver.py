# SPDX-License-Identifier: Apache-2.0
"""Driver of s-etcd: single puts and transactions through the HTTP gateway of etcd.

Each put and each transaction is one write that etcd must commit to its
write-ahead log. The driver uses only the Python standard library.
"""
import base64
import http.client
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import svc  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 1000)
PUTS = svc.env_int("BENCH_S_PUTS", 30)
TXNS = svc.env_int("BENCH_S_TXNS", 20)


def b64(text):
    return base64.b64encode(text.encode()).decode()


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    conn = http.client.HTTPConnection("127.0.0.1", number, timeout=30)

    def call(path, body):
        conn.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
        response = conn.getresponse()
        data = response.read()
        if response.status != 200:
            raise RuntimeError("%s: HTTP %d: %s" % (path, response.status, data[:200]))
        return json.loads(data)

    svc.retry(lambda: call("/v3/kv/range", {"key": b64("probe")}))

    def case(i):
        for p in range(PUTS):
            call("/v3/kv/put", {"key": b64("bench/%d/put-%d" % (i, p)), "value": b64("value-%d" % p)})
        for t in range(TXNS):
            key = b64("bench/%d/txn-%d" % (i, t))
            # If the key does not exist, create it. Otherwise read it.
            call(
                "/v3/kv/txn",
                {
                    "compare": [{"key": key, "target": "VERSION", "result": "EQUAL", "version": "0"}],
                    "success": [{"request_put": {"key": key, "value": b64("txn-%d" % t)}}],
                    "failure": [{"request_range": {"key": key}}],
                },
            )
        prefix = "bench/%d/" % i
        end = prefix[:-1] + chr(ord(prefix[-1]) + 1)
        reply = call("/v3/kv/deleterange", {"key": b64(prefix), "range_end": b64(end)})
        if int(reply.get("deleted", 0)) != PUTS + TXNS:
            raise RuntimeError("deleted %s keys, expected %d" % (reply.get("deleted"), PUTS + TXNS))

    sys.exit(svc.run_cases(CASES, case))


main()
