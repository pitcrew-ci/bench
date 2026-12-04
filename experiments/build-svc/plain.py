#!/usr/bin/env python3
"""Sum the durations of BuildKit steps from a --progress=plain log.

Usage: plain.py <log> <regex>
A step starts with a line "#<n> <title>". It ends with "#<n> DONE <s>s"
or "#<n> CACHED". The script prints the sum in ms of the steps whose
title matches <regex>. A step that is CACHED counts 0 ms.
"""
import re
import sys

STEP = re.compile(r"^#(\d+) (.*)$")
DONE = re.compile(r"^#(\d+) DONE ([0-9.]+)s")


def main(path, pattern):
    want = re.compile(pattern)
    titles = {}
    total = 0.0
    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n")
            m = DONE.match(line)
            if m:
                if want.search(titles.get(m.group(1), "")):
                    total += float(m.group(2))
                continue
            m = STEP.match(line)
            if m and m.group(1) not in titles:
                titles[m.group(1)] = m.group(2)
    print(int(round(total * 1000)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
