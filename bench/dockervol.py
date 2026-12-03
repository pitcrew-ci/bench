# SPDX-License-Identifier: Apache-2.0
"""Put the Docker volumes folder on a tmpfs (an experimental recipe).

`enable` stops Docker, mounts a tmpfs on /var/lib/docker/volumes, and starts
Docker again. All volume data is then in RAM, with no change to a test. The
functions take a command runner, so that a unit test uses a fake.
"""
import subprocess
import time

VOLUMES = "/var/lib/docker/volumes"


def sudo_run(args):
    """Run a command with sudo -n. Return the exit code."""
    return subprocess.run(["sudo", "-n"] + args, capture_output=True, text=True).returncode


def wait_docker(run, seconds=60, sleep=time.sleep):
    for _ in range(int(seconds)):
        if run(["docker", "info"]) == 0:
            return True
        sleep(1)
    return False


def _check(code, what):
    if code != 0:
        raise RuntimeError("dockervol: %s failed" % what)


def enable(size="4g", run=sudo_run):
    _check(run(["systemctl", "stop", "docker", "docker.socket"]), "stop docker")
    try:
        _check(run(["mount", "-t", "tmpfs", "-o", "size=" + size, "tmpfs", VOLUMES]), "mount")
    finally:
        _check(run(["systemctl", "start", "docker"]), "start docker")
    if not wait_docker(run):
        raise RuntimeError("dockervol: docker does not answer")


def disable(run=sudo_run):
    _check(run(["systemctl", "stop", "docker", "docker.socket"]), "stop docker")
    try:
        _check(run(["umount", VOLUMES]), "umount")
    finally:
        _check(run(["systemctl", "start", "docker"]), "start docker")
    if not wait_docker(run):
        raise RuntimeError("dockervol: docker does not answer")
