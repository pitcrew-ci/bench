#!/usr/bin/env python3
"""Wait until a MySQL protocol server answers "SELECT 1" over TCP.

Usage: ready.py <port> <timeout s>. Exit 0 when the query works, 1 on timeout.
"""
import sys
import time

import pymysql


def main(port, limit):
    deadline = time.monotonic() + limit
    while time.monotonic() < deadline:
        try:
            conn = pymysql.connect(host="127.0.0.1", port=port, user="root", password="", connect_timeout=2)
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
            conn.close()
            return 0
        except Exception:
            time.sleep(0.05)
    return 1


if __name__ == "__main__":
    sys.exit(main(int(sys.argv[1]), float(sys.argv[2])))
