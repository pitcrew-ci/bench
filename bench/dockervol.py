# SPDX-License-Identifier: Apache-2.0
"""Put the Docker volumes folder on a tmpfs (an experimental recipe).

`enable` stops Docker, mounts a tmpfs on /var/lib/docker/volumes, and starts
Docker again. All volume data is then in RAM, with no change to a test. The
functions take a command runner, so that a unit test uses a fake.
"""
import subprocess
import sys
import time

VOLUMES = "/var/lib/docker/volumes"


def sudo_run(args):
    """Run a command with sudo -n. Return the exit code."""
    result = subprocess.run(["sudo", "-n"] + args, capture_output=True, text=True)
    if args[0] == "journalctl":
        sys.stderr.write(result.stdout)
    if result.returncode != 0:
        sys.stderr.write("bench: dockervol: %s failed: %s\n" % (" ".join(args), result.stderr.strip()))
    return result.returncode


def wait_docker(run, seconds=60, sleep=time.sleep):
    for _ in range(int(seconds)):
        if run(["docker", "info"]) == 0:
            return True
        sleep(1)
    return False


def start_docker(run):
    """Start Docker. The unit can be in a failed state, so reset it and try twice."""
    run(["systemctl", "reset-failed", "docker", "docker.socket"])
    if run(["systemctl", "start", "docker.socket", "docker"]) == 0:
        return 0
    run(["journalctl", "-u", "docker", "-n", "20", "--no-pager"])
    time.sleep(3)
    run(["systemctl", "reset-failed", "docker", "docker.socket"])
    return run(["systemctl", "start", "docker.socket", "docker"])


def _check(code, what):
    if code != 0:
        raise RuntimeError("dockervol: %s failed" % what)


def enable(size="4g", run=sudo_run):
    _check(run(["systemctl", "stop", "docker", "docker.socket"]), "stop docker")
    try:
        _check(run(["mount", "-t", "tmpfs", "-o", "size=" + size, "tmpfs", VOLUMES]), "mount")
    finally:
        _check(start_docker(run), "start docker")
    if not wait_docker(run):
        raise RuntimeError("dockervol: docker does not answer")


def disable(run=sudo_run):
    _check(run(["systemctl", "stop", "docker", "docker.socket"]), "stop docker")
    try:
        _check(run(["umount", VOLUMES]), "umount")
    finally:
        _check(start_docker(run), "start docker")
    if not wait_docker(run):
        raise RuntimeError("dockervol: docker does not answer")
