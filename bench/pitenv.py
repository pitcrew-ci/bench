# SPDX-License-Identifier: Apache-2.0
"""The pit environment of the harness.

The harness never changes its own environment. It captures the values
that `pit undercut` exports and gives them only to the runs of a variant
that asks for nosync.

On macOS, pit exports no job-wide library variable. It exports
PIT_NOSYNC_LIB, and a cell starts its program with `pit undercut exec`.
"""
import os
import platform
import subprocess

NOSYNC_KEYS = ("LD_PRELOAD", "NOSYNC_MODE", "NOSYNC_DIR")
# The keys of macOS. The harness removes all of them from an off run.
MACOS_KEYS = ("PIT_NOSYNC_LIB", "NOSYNC_MODE", "NOSYNC_DIR", "DYLD_INSERT_LIBRARIES", "NOSYNC_INHERIT")


def is_macos(system=None):
    return (system or platform.system()) == "Darwin"


def _keys(system=None):
    return MACOS_KEYS if is_macos(system) else NOSYNC_KEYS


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


def base_env(work, github_env, system=None):
    """Return the environment of a pit call with a private results folder."""
    env = dict(os.environ)
    for key in _keys(system):
        env.pop(key, None)
    env["GITHUB_ENV"] = github_env
    env["PIT_DIR"] = os.path.join(work, "pit")
    env["GITHUB_ACTIONS"] = "true"
    return env


def capture(pit_bin, work, system=None):
    """Run `pit undercut` with a private GITHUB_ENV and return the nosync values.

    The library key is LD_PRELOAD on Linux and PIT_NOSYNC_LIB on macOS.
    """
    os.makedirs(work, exist_ok=True)
    github_env = os.path.join(work, "pit.env")
    open(github_env, "w", encoding="utf-8").close()
    result = subprocess.run(
        [pit_bin, "undercut", "--profile", "fast", "--nosync", "skip"],
        env=base_env(work, github_env, system),
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise PitEnvError("pit undercut failed: " + result.stderr.strip())
    parsed = parse_env_file(github_env)
    keys = _keys(system)
    captured = {k: parsed[k] for k in keys if k in parsed}
    lib_key = "PIT_NOSYNC_LIB" if is_macos(system) else "LD_PRELOAD"
    if lib_key not in captured:
        raise PitEnvError("pit undercut gave no %s: %s" % (lib_key, result.stderr.strip()))
    return captured


def run_env(base, variant, captured, run_dir, system=None):
    """Return the environment of one run.

    The nosync variables are removed from the base. They return only for a
    variant with the key `nosync`. On macOS the library variable is
    PIT_NOSYNC_LIB: only a program that the cell starts with
    `pit undercut exec` gets the library.
    """
    keys = _keys(system)
    env = dict(base)
    for key in keys:
        env.pop(key, None)
    mode = variant.get("nosync")
    if mode:
        if is_macos(system):
            env["PIT_NOSYNC_LIB"] = captured["PIT_NOSYNC_LIB"]
        else:
            env["LD_PRELOAD"] = captured["LD_PRELOAD"]
        env["NOSYNC_MODE"] = mode
        env["NOSYNC_DIR"] = os.path.join(run_dir, "nosync")
    for key, value in (variant.get("env") or {}).items():
        if key in keys:
            continue
        env[key] = str(value)
    return env
