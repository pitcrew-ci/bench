# SPDX-License-Identifier: Apache-2.0
"""Raw fsync rate of a disk."""
import os
import time


def measure(directory, seconds=5):
    """Write 4 KiB and call fsync in a loop. Return calls for each second."""
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, "fsync-rate.tmp")
    block = b"\0" * 4096
    calls = 0
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        start = time.monotonic()
        while True:
            os.write(fd, block)
            os.fsync(fd)
            calls += 1
            elapsed = time.monotonic() - start
            if elapsed >= seconds:
                break
    finally:
        os.close(fd)
        os.unlink(path)
    return calls / elapsed
