# SPDX-License-Identifier: Apache-2.0
"""Driver of s-redpanda: a topic and messages produced one by one with acks=all."""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import svc  # noqa: E402
from kafka import KafkaProducer  # noqa: E402
from kafka.admin import KafkaAdminClient, NewTopic  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 160)
MESSAGES = svc.env_int("BENCH_S_MESSAGES", 40)


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    servers = "127.0.0.1:%d" % number
    admin = svc.retry(lambda: KafkaAdminClient(bootstrap_servers=servers, request_timeout_ms=30000))
    producer = svc.retry(lambda: KafkaProducer(bootstrap_servers=servers, acks="all", linger_ms=0, retries=5))

    # A name of its own for each run: Redpanda removes a deleted topic later.
    stamp = time.time_ns()

    def case(i):
        topic = "bench-%d-%d" % (stamp, i)
        admin.create_topics([NewTopic(name=topic, num_partitions=1, replication_factor=1)])
        for m in range(MESSAGES):
            # One message, then wait for the acknowledgement of all replicas.
            producer.send(topic, b"message-%d" % m).get(timeout=30)
        admin.delete_topics([topic])

    sys.exit(svc.run_cases(CASES, case))


main()
