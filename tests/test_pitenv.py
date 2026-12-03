# SPDX-License-Identifier: Apache-2.0
import os
import stat
import tempfile
import unittest

from bench import pitenv

FAKE_PIT = """#!/bin/sh
{
echo "LD_PRELOAD=/lib/fake-nosync.so"
echo "NOSYNC_MODE=skip"
echo "NOSYNC_DIR=/tmp/fake-dir"
} >> "$GITHUB_ENV"
"""

FAKE_PIT_HEREDOC = """#!/bin/sh
{
echo "LD_PRELOAD<<EOF_1"
echo "/lib/fake-nosync.so"
echo "EOF_1"
echo "NOSYNC_MODE=skip"
echo "NOSYNC_DIR<<EOF_2"
echo "/tmp/fake-dir"
echo "EOF_2"
} >> "$GITHUB_ENV"
"""


def make_pit(directory, text):
    path = os.path.join(directory, "pit")
    with open(path, "w") as handle:
        handle.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


class PitEnvTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_capture_returns_three_values(self):
        pit = make_pit(self.tmp.name, FAKE_PIT)
        got = pitenv.capture(pit, os.path.join(self.tmp.name, "work"))
        self.assertEqual(
            got,
            {"LD_PRELOAD": "/lib/fake-nosync.so", "NOSYNC_MODE": "skip", "NOSYNC_DIR": "/tmp/fake-dir"},
        )

    def test_capture_does_not_change_os_environ(self):
        pit = make_pit(self.tmp.name, FAKE_PIT)
        pitenv.capture(pit, os.path.join(self.tmp.name, "work"))
        self.assertNotIn("LD_PRELOAD", os.environ)
        self.assertNotIn("NOSYNC_MODE", os.environ)

    def test_heredoc_form_parses(self):
        pit = make_pit(self.tmp.name, FAKE_PIT_HEREDOC)
        got = pitenv.capture(pit, os.path.join(self.tmp.name, "work"))
        self.assertEqual(got["LD_PRELOAD"], "/lib/fake-nosync.so")
        self.assertEqual(got["NOSYNC_DIR"], "/tmp/fake-dir")

    def test_off_variant_has_no_preload_even_if_base_has_one(self):
        captured = {"LD_PRELOAD": "/lib/x.so", "NOSYNC_MODE": "skip", "NOSYNC_DIR": "/d"}
        base = {"LD_PRELOAD": "/lib/other.so", "NOSYNC_MODE": "skip", "PATH": "/bin"}
        env = pitenv.run_env(base, {"id": "off"}, captured, "/run")
        self.assertNotIn("LD_PRELOAD", env)
        self.assertNotIn("NOSYNC_MODE", env)
        self.assertNotIn("NOSYNC_DIR", env)
        self.assertEqual(env["PATH"], "/bin")

    def test_off_variant_ignores_preload_in_variant_env(self):
        captured = {"LD_PRELOAD": "/lib/x.so"}
        variant = {"id": "off", "env": {"LD_PRELOAD": "/lib/y.so", "A": "1"}}
        env = pitenv.run_env({}, variant, captured, "/run")
        self.assertNotIn("LD_PRELOAD", env)
        self.assertEqual(env["A"], "1")

    def test_nosync_variant_has_preload(self):
        captured = {"LD_PRELOAD": "/lib/x.so", "NOSYNC_MODE": "skip", "NOSYNC_DIR": "/d"}
        env = pitenv.run_env({}, {"id": "nosync", "nosync": "skip"}, captured, "/run")
        self.assertEqual(env["LD_PRELOAD"], "/lib/x.so")
        self.assertEqual(env["NOSYNC_MODE"], "skip")
        self.assertEqual(env["NOSYNC_DIR"], "/run/nosync")


if __name__ == "__main__":
    unittest.main()
