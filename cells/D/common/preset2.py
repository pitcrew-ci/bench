# SPDX-License-Identifier: Apache-2.0
"""Read the compose format of `pit garage preset` and write files for the D cells.

Usage:
  preset2.py override OUT --map pitname=composekey ...   (compose override file, JSON)
  preset2.py json OUT --map pitname=key ...              (preset.json for preset-code)
The pit binary is `pit` on the PATH, or the PIT environment variable.
"""
import json
import os
import subprocess
import sys


def scalar(text):
    text = text.strip()
    if text[:1] in ('"', "'"):
        return json.loads(text) if text[0] == '"' else text[1:-1]
    return text


def parse(text):
    """Parse the simple YAML that pit prints. Return {service: {command, environment, tmpfs}}."""
    services = {}
    current = None
    field = None
    for line in text.split("\n"):
        if not line.strip() or line.startswith("#") or line.startswith("note:") or line.startswith("services:"):
            continue
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()
        if indent == 4 and stripped.endswith(":"):
            current = stripped[:-1]
            services[current] = {"command": [], "environment": {}, "tmpfs": []}
            field = None
        elif indent == 8 and current:
            key, _, value = stripped.partition(":")
            field = key
            if value.strip() and key == "image":
                pass
        elif indent >= 12 and current and field:
            if stripped.startswith("- "):
                item = scalar(stripped[2:])
                if field == "command":
                    services[current]["command"].append(item)
                elif field == "tmpfs":
                    services[current]["tmpfs"].append(item)
            elif field == "environment":
                key, _, value = stripped.partition(":")
                services[current]["environment"][key.strip()] = scalar(value)
    return services


def preset(spec):
    """spec is NAME or NAME@VERSION."""
    name, _, version = spec.partition("@")
    pit = os.environ.get("PIT") or "pit"
    cmd = [pit, "garage", "preset", name, "--format", "compose"]
    if version:
        cmd += ["--version", version]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return parse(out.stdout)[name]


def override_environment(env):
    """Drop POSTGRES_PASSWORD. pit 0.4.4 also sets it. The cell keeps its own password,
    because the tests of the project connect with it."""
    return {k: v for k, v in env.items() if k != "POSTGRES_PASSWORD"}


def main(argv):
    mode, out_path = argv[1], argv[2]
    mapping = dict(a.split("=", 1) for a in argv[3:] if "=" in a)
    result = {}
    for pit_name, key in mapping.items():
        entry = preset(pit_name)
        if mode == "override":
            part = {}
            if entry["command"]:
                part["command"] = entry["command"]
            env = override_environment(entry["environment"])
            if env:
                part["environment"] = env
            if entry["tmpfs"]:
                part["tmpfs"] = entry["tmpfs"]
            result[key] = part
        else:
            result[key] = {"command": entry["command"], "env": entry["environment"], "tmpfs": entry["tmpfs"]}
    doc = {"services": result} if mode == "override" else result
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(doc, handle, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
