# SPDX-License-Identifier: Apache-2.0
import unittest

from bench import dockervol


class Recorder:
    def __init__(self, fail=None):
        self.calls = []
        self.fail = fail

    def __call__(self, args):
        self.calls.append(args)
        if self.fail and args[:2] == self.fail:
            return 1
        return 0


class DockerVolTest(unittest.TestCase):
    def test_enable_order(self):
        run = Recorder()
        dockervol.enable("2g", run)
        self.assertEqual(run.calls[0], ["systemctl", "stop", "docker", "docker.socket"])
        self.assertEqual(run.calls[1], ["mount", "-t", "tmpfs", "-o", "size=2g", "tmpfs", "/var/lib/docker/volumes"])
        self.assertEqual(run.calls[2], ["systemctl", "reset-failed", "docker", "docker.socket"])
        self.assertEqual(run.calls[3], ["systemctl", "start", "docker.socket", "docker"])
        self.assertEqual(run.calls[4], ["docker", "info"])

    def test_disable_order(self):
        run = Recorder()
        dockervol.disable(run)
        self.assertEqual([c[0] for c in run.calls], ["systemctl", "umount", "systemctl", "systemctl", "docker"])

    def test_docker_starts_again_after_a_failed_mount(self):
        run = Recorder(fail=["mount", "-t"])
        with self.assertRaises(RuntimeError):
            dockervol.enable("2g", run)
        self.assertIn(["systemctl", "start", "docker.socket", "docker"], run.calls)

    def test_docker_starts_again_after_a_failed_umount(self):
        run = Recorder(fail=["umount", "/var/lib/docker/volumes"])
        with self.assertRaises(RuntimeError):
            dockervol.disable(run)
        self.assertIn(["systemctl", "start", "docker.socket", "docker"], run.calls)


if __name__ == "__main__":
    unittest.main()
