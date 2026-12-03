# SPDX-License-Identifier: Apache-2.0
"""The pit environment of the harness.

The harness never changes its own environment. It captures the values
that `pit undercut` exports and gives them only to the runs of a variant
that asks for nosync.
"""
import os
import subprocess

NOSYNC_KEYS = ("LD_PRELOAD", "NOSYNC_MODE", "NOSYNC_DIR")


class PitEnvError(RuntimeError):
    pass


def parse_env_file(path):
    """Parse a GITHUB_ENV file: NAME=value lines and NAME<<DELIM blocks."""
    values = {}
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if not line:
            continue
        if "<<" in line and ("=" not in line or line.index("<<") < line.index("=")):
            name, delim = line.split("<<", 1)
            body = []
            while i < len(lines) and lines[i] != delim:
                body.append(lines[i])
                i += 1
            i += 1
            values[name] = "\n".join(body)
        elif "=" in line:
            name, value = line.split("=", 1)
            values[name] = value
    return values


def base_env(work, github_env):
    """Return the environment of a pit call with a private results folder."""
    env = dict(os.environ)
    for key in NOSYNC_KEYS:
        env.pop(key, None)
    env["GITHUB_ENV"] = github_env
    env["PIT_DIR"] = os.path.join(work, "pit")
    env["GITHUB_ACTIONS"] = "true"
    return env


def capture(pit_bin, work):
    """Run `pit undercut` with a private GITHUB_ENV and return the nosync values."""
    os.makedirs(work, exist_ok=True)
    github_env = os.path.join(work, "pit.env")
    open(github_env, "w", encoding="utf-8").close()
    result = subprocess.run(
        [pit_bin, "undercut", "--profile", "fast", "--nosync", "skip"],
        env=base_env(work, github_env),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise PitEnvError("pit undercut failed: " + result.stderr.strip())
    parsed = parse_env_file(github_env)
    captured = {k: parsed[k] for k in NOSYNC_KEYS if k in parsed}
    if "LD_PRELOAD" not in captured:
        raise PitEnvError("pit undercut gave no LD_PRELOAD: " + result.stderr.strip())
    return captured


def run_env(base, variant, captured, run_dir):
    """Return the environment of one run.

    The three nosync variables are removed from the base. They return only
    for a variant with the key `nosync`.
    """
    env = dict(base)
    for key in NOSYNC_KEYS:
        env.pop(key, None)
    mode = variant.get("nosync")
    if mode:
        env["LD_PRELOAD"] = captured["LD_PRELOAD"]
        env["NOSYNC_MODE"] = mode
        env["NOSYNC_DIR"] = os.path.join(run_dir, "nosync")
    for key, value in (variant.get("env") or {}).items():
        if key in NOSYNC_KEYS:
            continue
        env[key] = str(value)
    return env
