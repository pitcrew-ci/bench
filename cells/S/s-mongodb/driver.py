# SPDX-License-Identifier: Apache-2.0
"""Driver of s-mongodb: a new collection and single inserts with journal write concern."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
import pymongo  # noqa: E402
import svc  # noqa: E402
from pymongo.write_concern import WriteConcern  # noqa: E402

CASES = svc.env_int("BENCH_S_CASES", 2800)
ROWS = svc.env_int("BENCH_S_ROWS", 40)


def main():
    number = svc.port()
    svc.wait_port("127.0.0.1", number)
    client = pymongo.MongoClient("127.0.0.1", number, serverSelectionTimeoutMS=60000)
    svc.retry(lambda: client.admin.command("ping"))
    db = client["bench"]

    def case(i):
        name = "c%d" % i
        coll = db.get_collection(name, write_concern=WriteConcern(w=1, j=True))
        db.create_collection(name)
        for r in range(ROWS):
            coll.insert_one({"r": r, "v": "row-%d" % r})
        db.drop_collection(name)

    sys.exit(svc.run_cases(CASES, case))


main()
