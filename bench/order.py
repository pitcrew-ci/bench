# SPDX-License-Identifier: Apache-2.0
"""Run order of a cell: seeded, mirrored blocks."""
import hashlib
import random


def seed(campaign, window, cell, job_index):
    """Return the seed text of one job."""
    return "%s|%s|%s|%s" % (campaign, window, cell, job_index)


def _rng(seed_text, block):
    digest = hashlib.sha256((seed_text + str(block)).encode("utf-8")).digest()
    return random.Random(int.from_bytes(digest, "big"))


def mirrored(variants, blocks, seed):
    """Return the run order.

    Each item is a dict with block, half, position and variant. Half 1 is
    a seeded shuffle of the variants. Half 2 is half 1 in reverse.
    Block numbers and positions start at 1.
    """
    items = []
    for block in range(1, blocks + 1):
        half1 = list(variants)
        _rng(seed, block).shuffle(half1)
        for half, names in ((1, half1), (2, list(reversed(half1)))):
            for position, name in enumerate(names, start=1):
                items.append(
                    {"block": block, "half": half, "position": position, "variant": name}
                )
    return items
