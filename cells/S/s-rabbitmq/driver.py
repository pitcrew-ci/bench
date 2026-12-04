# SPDX-License-Identifier: Apache-2.0
"""Driver of s-rabbitmq: a durable queue and persistent messages with publisher confirms."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import pika  # noqa: E402
import svc  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 1500)
MESSAGES = svc.env_int("BENCH_S_MESSAGES", 50)


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    params = pika.ConnectionParameters("127.0.0.1", number, credentials=pika.PlainCredentials("guest", "guest"))
    conn = svc.retry(lambda: pika.BlockingConnection(params))
    ch = conn.channel()
    ch.confirm_delivery()

    def case(i):
        queue = "bench-%d" % i
        ch.queue_declare(queue=queue, durable=True)
        for m in range(MESSAGES):
            ch.basic_publish("", queue, b"message-%d" % m, pika.BasicProperties(delivery_mode=2), mandatory=True)
        ch.queue_delete(queue=queue)

    sys.exit(svc.run_cases(CASES, case))


main()
