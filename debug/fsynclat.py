# SPDX-License-Identifier: Apache-2.0
"""Print the latency of sync calls in a directory."""
import os
import sys
import time


def stats(name, samples):
    samples.sort()
    n = len(samples)
    print(
        "%-28s n=%d mean=%.0f us p50=%.0f us p90=%.0f us p99=%.0f us max=%.0f us"
        % (
            name,
            n,
            sum(samples) / n * 1e6,
            samples[n // 2] * 1e6,
            samples[int(n * 0.9)] * 1e6,
            samples[int(n * 0.99)] * 1e6,
            samples[-1] * 1e6,
        )
    )


def loop(path, n, size, append, call, flags=0):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | flags, 0o600)
    block = b"x" * size
    if not append:
        # Make a 16 MiB file first, as PostgreSQL does for a WAL segment.
        os.write(fd, b"\0" * (16 << 20))
        os.fsync(fd)
    out = []
    for i in range(n):
        if not append:
            os.lseek(fd, (i * size) % (16 << 20), os.SEEK_SET)
        t0 = time.perf_counter()
        os.write(fd, block)
        if call:
            call(fd)
        out.append(time.perf_counter() - t0)
    os.close(fd)
    os.unlink(path)
    return out


def main():
    directory = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 1000
    path = os.path.join(directory, "fsynclat.tmp")
    stats("append 4k + fsync", loop(path, n, 4096, True, os.fsync))
    stats("overwrite 8k + fdatasync", loop(path, n, 8192, False, os.fdatasync))
    stats("overwrite 8k + fsync", loop(path, n, 8192, False, os.fsync))
    stats("overwrite 8k, O_DSYNC", loop(path, n, 8192, False, None, os.O_DSYNC))
    stats("overwrite 8k, no sync", loop(path, n, 8192, False, None))


main()
