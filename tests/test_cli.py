# SPDX-License-Identifier: Apache-2.0
import subprocess
import sys
import unittest


class CliTest(unittest.TestCase):
    def test_help_exits_with_zero(self):
        result = subprocess.run(
            [sys.executable, "-m", "bench", "--help"], capture_output=True, text=True
        )
        self.assertEqual(result.returncode, 0)
        self.assertIn("run", result.stdout)


if __name__ == "__main__":
    unittest.main()
