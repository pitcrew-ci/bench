# SPDX-License-Identifier: Apache-2.0
"""Shared helpers of the suite S drivers."""
import os
import socket
import sys
import time


def env_int(name, default):
    return int(os.environ.get(name, str(default)))


def port():
    if os.environ.get("BENCH_DRIVER_PORT"):
        return int(os.environ["BENCH_DRIVER_PORT"])
    variant = os.environ["BENCH_VARIANT"].upper().replace("-", "_")
    return int(os.environ["BENCH_SVC_%s_PORT" % variant])


def wait_port(host, number, seconds=120):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, number), timeout=2):
                return
        except OSError:
            time.sleep(0.5)
    raise RuntimeError("no connection to %s:%d" % (host, number))


def retry(fn, seconds=120):
    """Call fn until it works. A service can need some seconds after unpause."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            return fn()
        except Exception:
            if time.monotonic() > deadline:
                raise
            time.sleep(0.5)


def run_cases(count, case):
    """Run count test cases. Write cases_ok to result.txt. Return the exit code."""
    ok = 0
    for i in range(count):
        try:
            case(i)
            ok += 1
        except Exception as err:  # a failed case is data, not a crash
            print("case %d failed: %s" % (i, err), file=sys.stderr)
    target = os.environ.get("BENCH_RESULT_FILE") or os.path.join(os.environ["BENCH_RUN_DIR"], "result.txt")
    with open(target, "w", encoding="utf-8") as handle:
        handle.write("cases_ok=%d\ncases=%d\n" % (ok, count))
    return 0 if ok == count else 1
