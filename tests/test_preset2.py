# SPDX-License-Identifier: Apache-2.0
import importlib.util
import os
import unittest

PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "cells", "D", "common", "preset2.py")


def load():
    spec = importlib.util.spec_from_file_location("preset2", PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class OverrideEnvironmentTest(unittest.TestCase):
    def test_password_is_dropped_and_other_keys_stay(self):
        env = {"POSTGRES_PASSWORD": "postgres", "POSTGRES_INITDB_ARGS": "--no-sync"}
        self.assertEqual(load().override_environment(env), {"POSTGRES_INITDB_ARGS": "--no-sync"})


if __name__ == "__main__":
    unittest.main()
