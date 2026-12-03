# SPDX-License-Identifier: Apache-2.0
"""Checks of pins and cells. The workflow files are parsed as text."""
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEX40 = re.compile(r"^[0-9a-f]{40}$")
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)(?:\s*#\s*(\S+))?")
IMAGE = re.compile(r"^(\s*)image:\s*(\S+)")
SERVICES = re.compile(r"^(\s*)services:\s*$")


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def workflow_files(root):
    files = sorted(glob.glob(os.path.join(root, ".github", "workflows", "*.yml")))
    files += sorted(glob.glob(os.path.join(root, ".github", "actions", "*", "action.yml")))
    return files


def check_pins(root=ROOT):
    """Return a list of error texts. An empty list means that the pins are right."""
    errors = []
    images = _load(os.path.join(root, "images.lock.json"))
    lock = _load(os.path.join(root, "bench.lock.json"))
    for path in workflow_files(root):
        rel = os.path.relpath(path, root)
        with open(path, encoding="utf-8") as handle:
            lines = handle.read().split("\n")
        services_indent = None
        for number, line in enumerate(lines, start=1):
            stripped = line.strip()
            indent = len(line) - len(line.lstrip())
            if services_indent is not None and stripped and not stripped.startswith("#") and indent <= services_indent:
                services_indent = None
            m = SERVICES.match(line)
            if m:
                services_indent = len(m.group(1))
                continue
            m = USES.match(line)
            if m:
                target, comment = m.group(1), m.group(2)
                if target.startswith("./") or target.startswith("docker://"):
                    continue
                name, _, ref = target.partition("@")
                if not HEX40.match(ref):
                    errors.append("%s:%d: uses %s has no 40-hex ref" % (rel, number, name))
                if name == "pitcrew-ci/action":
                    if ref != lock["action_ref"]:
                        errors.append("%s:%d: action ref differs from bench.lock.json" % (rel, number))
                    if comment != lock["action_tag"]:
                        errors.append("%s:%d: action tag comment differs from bench.lock.json" % (rel, number))
                continue
            if services_indent is not None:
                m = IMAGE.match(line)
                if m:
                    image = m.group(2)
                    name, _, digest = image.partition("@")
                    if not digest:
                        errors.append("%s:%d: service image %s has no digest" % (rel, number, name))
                        continue
                    if not any(v["image"] == name and v["digest"] == digest for v in images.values()):
                        errors.append("%s:%d: image %s digest is not in images.lock.json" % (rel, number, image))
    return errors


def check_cells(root=ROOT):
    errors = []
    cells = _load(os.path.join(root, "cells", "cells.json"))
    by_id = {}
    for c in cells:
        if c["id"] in by_id:
            errors.append("cells.json: duplicate cell %s" % c["id"])
        by_id[c["id"]] = c
    folders = {}
    for path in glob.glob(os.path.join(root, "cells", "*", "*", "cell.json")):
        folders[os.path.basename(os.path.dirname(path))] = path
    for cid, c in by_id.items():
        if c["kind"] == "placeholder":
            continue
        path = folders.get(cid)
        if path is None:
            if c.get("state") == "planned":
                continue
            errors.append("cell %s has no folder with cell.json" % cid)
            continue
        spec = _load(path)
        if [v["id"] for v in spec["variants"]] != c["variants"]:
            errors.append("cell %s: variants differ between cells.json and cell.json" % cid)
        if spec.get("suite") != c["suite"]:
            errors.append("cell %s: suite differs between cells.json and cell.json" % cid)
    for cid in folders:
        if cid not in by_id:
            errors.append("cell folder %s is not in cells.json" % cid)
    return errors


def run(which, root=ROOT):
    funcs = {"pins": check_pins, "cells": check_cells}
    errors = funcs[which](root)
    for e in errors:
        print("check %s: %s" % (which, e))
    if not errors:
        print("check %s: ok" % which)
    return 1 if errors else 0
