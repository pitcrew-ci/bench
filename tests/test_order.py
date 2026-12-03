# SPDX-License-Identifier: Apache-2.0
import unittest

from bench import order


class OrderTest(unittest.TestCase):
    def test_same_seed_same_order(self):
        a = order.mirrored(["off", "a", "b"], 3, "s1")
        b = order.mirrored(["off", "a", "b"], 3, "s1")
        self.assertEqual(a, b)

    def test_half_two_is_reverse_of_half_one(self):
        items = order.mirrored(["off", "a", "b"], 2, "s1")
        for block in (1, 2):
            h1 = [i["variant"] for i in items if i["block"] == block and i["half"] == 1]
            h2 = [i["variant"] for i in items if i["block"] == block and i["half"] == 2]
            self.assertEqual(h2, list(reversed(h1)))

    def test_each_variant_once_in_each_half(self):
        items = order.mirrored(["off", "a", "b"], 2, "s2")
        for block in (1, 2):
            for half in (1, 2):
                names = [i["variant"] for i in items if i["block"] == block and i["half"] == half]
                self.assertEqual(sorted(names), ["a", "b", "off"])

    def test_both_first_variants_occur(self):
        firsts = set()
        for n in range(100):
            items = order.mirrored(["off", "pit"], 1, order.seed("c", 1, "cell", n))
            firsts.add(items[0]["variant"])
        self.assertEqual(firsts, {"off", "pit"})

    def test_seed_text(self):
        self.assertEqual(order.seed("c1", 2, "h-sqlite", 3), "c1|2|h-sqlite|3")


if __name__ == "__main__":
    unittest.main()
