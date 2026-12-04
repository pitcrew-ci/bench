#!/usr/bin/env python3
"""Wait until the database answers SELECT 1 over TCP. Usage: ready.py DB PORT SECONDS.

Exits with 0 when the query works, and with 1 after SECONDS seconds.
"""
import sys
import time


def query(db, port):
    if db == "postgres":
        import psycopg
        with psycopg.connect("host=127.0.0.1 port=%d user=postgres password=postgres dbname=postgres connect_timeout=2" % port) as c:
            c.execute("SELECT 1")
    else:
        import pymysql
        c = pymysql.connect(host="127.0.0.1", port=port, user="root", password="", connect_timeout=2)
        try:
            c.cursor().execute("SELECT 1")
        finally:
            c.close()


def main():
    db, port, seconds = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
    deadline = time.monotonic() + seconds
    while True:
        try:
            query(db, port)
            return 0
        except Exception as err:  # the server is not ready yet
            if time.monotonic() > deadline:
                print("not ready: %s" % err, file=sys.stderr)
                return 1
            time.sleep(0.1)


sys.exit(main())
