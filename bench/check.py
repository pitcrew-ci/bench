# SPDX-License-Identifier: Apache-2.0
"""Checks of pins and cells. The workflow files are parsed as text."""
import glob
import json
import os
import re
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEX40 = re.compile(r"^[0-9a-f]{40}$")
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)(?:\s*#\s*(\S+))?")
IMAGE = re.compile(r"^(\s*)image:\s*(\S+)")
MATRIX_IMAGE = re.compile(r"^\s*image:\s*\$\{\{\s*matrix\.image\s*\}\}\s*(?:#\s*pins:\s*(\S+)\s*)?$")
SERVICES = re.compile(r"^(\s*)(?:services|container):\s*$")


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
                    # An experiment workflow can use a newer action that bench.lock.json lists
                    # in experiment_actions (tag to ref). The campaign keeps action_ref.
                    extra = lock.get("experiment_actions", {})
                    if os.path.basename(rel).startswith("experiments-") and comment in extra:
                        if ref != extra[comment]:
                            errors.append("%s:%d: action ref differs from experiment_actions in bench.lock.json" % (rel, number))
                        continue
                    if ref != lock["action_ref"]:
                        errors.append("%s:%d: action ref differs from bench.lock.json" % (rel, number))
                    if comment != lock["action_tag"]:
                        errors.append("%s:%d: action tag comment differs from bench.lock.json" % (rel, number))
                continue
            if services_indent is not None:
                m = IMAGE.match(line)
                if m:
                    image = m.group(2)
                    if "${{" in line:
                        # An image from a matrix is allowed only with a comment that names the file that pins it.
                        mm = MATRIX_IMAGE.match(line)
                        if not mm:
                            errors.append("%s:%d: service image %s is not exactly ${{ matrix.image }}" % (rel, number, image))
                        elif not mm.group(1):
                            errors.append("%s:%d: service image %s has no digest" % (rel, number, image))
                        elif not os.path.exists(os.path.join(root, mm.group(1))):
                            errors.append("%s:%d: pins path %s does not exist" % (rel, number, mm.group(1)))
                        continue
                    name, _, digest = image.partition("@")
                    if not digest:
                        errors.append("%s:%d: service image %s has no digest" % (rel, number, name))
                        continue
                    if not any(v["image"] == name and v["digest"] == digest for v in images.values()):
                        errors.append("%s:%d: image %s digest is not in images.lock.json" % (rel, number, image))
    errors += check_runner_labels(root)
    return errors


RUNNER_CHECKED = (
    "suite-host.yml", "suite-services.yml", "suite-docker.yml", "suite-real.yml",
    "suite-negative.yml", "suite-toolchain.yml", "qualify.yml",
)
RUNS_ON = re.compile(r"^\s*runs-on:\s*\[?\s*(ubuntu-[0-9][0-9.]*)\s*\]?\s*(?:#.*)?$")


def check_runner_labels(root=ROOT):
    """The suites and qualify use the runner label of bench.lock.json."""
    errors = []
    label = _load(os.path.join(root, "bench.lock.json"))["runner_label"]
    folder = os.path.join(root, ".github", "workflows")
    names = set(RUNNER_CHECKED)
    if os.path.isdir(folder):
        names |= {n for n in os.listdir(folder) if n.startswith("pair-") and n.endswith(".yml")}
    for name in sorted(names):
        path = os.path.join(folder, name)
        if not os.path.exists(path):
            continue
        rel = os.path.relpath(path, root)
        with open(path, encoding="utf-8") as handle:
            for number, line in enumerate(handle.read().split("\n"), start=1):
                m = RUNS_ON.match(line)
                if m and m.group(1) != label:
                    errors.append("%s:%d: runs-on %s differs from runner_label %s in bench.lock.json" % (rel, number, m.group(1), label))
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
            if c.get("state") == "planned" or c.get("alias") or c.get("workflow_only"):
                continue
            errors.append("cell %s has no folder with cell.json" % cid)
            continue
        spec = _load(path)
        if [v["id"] for v in spec["variants"]] != c["variants"]:
            errors.append("cell %s: variants differ between cells.json and cell.json" % cid)
        if spec.get("suite") != c["suite"]:
            errors.append("cell %s: suite differs between cells.json and cell.json" % cid)
        for variant, base in (c.get("baseline") or {}).items():
            if variant not in c["variants"] or base not in c["variants"] or variant == base:
                errors.append("cell %s: baseline %s -> %s names a variant that the cell does not have" % (cid, variant, base))
    for cid in folders:
        if cid not in by_id:
            errors.append("cell folder %s is not in cells.json" % cid)
    errors += check_macos(root, cells)
    return errors


MATRIX_RUNNER = re.compile(r"^\s*runner:\s*\[([^\]]*)\]")


def check_macos(root, cells):
    """Compare the cells of suite M with the workflow suite-macos.yml.

    Each M cell names the runner labels of the matrix in "runners", and the
    workflow runs each M cell.
    """
    errors = []
    mac = [c for c in cells if c.get("suite") == "M"]
    if not mac:
        return errors
    path = os.path.join(root, ".github", "workflows", "suite-macos.yml")
    if not os.path.exists(path):
        return ["suite M has cells, but .github/workflows/suite-macos.yml does not exist"]
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    labels = None
    for line in text.split("\n"):
        m = MATRIX_RUNNER.match(line)
        if m:
            labels = [v.strip().strip("'\"") for v in m.group(1).split(",") if v.strip()]
            break
    if labels is None:
        return ["suite-macos.yml has no matrix line runner: [...]"]
    for c in mac:
        if c.get("runners") != labels:
            errors.append("cell %s: runners differ from the matrix of suite-macos.yml" % c["id"])
        if "cell: cells/M/%s\n" % c["id"] not in text:
            errors.append("cell %s is not in suite-macos.yml" % c["id"])
    return errors


def parse_services_text(text):
    """Parse one service entry of the text that `pit garage preset --format services` prints.

    Return a dict with image, command, env (dict) and options. The same
    parser reads the entries of a workflow file.
    """
    entry = {"image": None, "command": None, "env": {}, "options": ""}
    mode = None
    options = []
    base = None
    for line in text.split("\n"):
        if base is None and line.strip().startswith("image:"):
            base = len(line) - len(line.lstrip())
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("note:"):
            continue
        indent = len(line) - len(line.lstrip())
        key, _, value = stripped.partition(":")
        value = value.strip()
        if indent == base and key in ("image", "command", "env", "ports", "options"):
            mode = key
            if key == "image":
                image = value.split()[0].split("@")[0]
                head, _, tail = image.rpartition("/")
                entry["image"] = head + ("/" if head else "") + tail.split(":")[0]
            elif key == "command":
                entry["command"] = value
            elif key == "options" and value not in (">-", ">", ""):
                options.append(value)
        elif mode == "env" and indent > base:
            entry["env"][key.strip()] = value.strip('"')
        elif mode == "options" and indent > base:
            options.append(stripped)
    entry["options"] = " ".join(options)
    entry["tmpfs"] = re.findall(r"--tmpfs\s+([^:\s]+)", entry["options"])
    return entry


def workflow_service_blocks(path):
    """Return {service key: block text} of the services sections in a workflow."""
    with open(path, encoding="utf-8") as handle:
        lines = handle.read().split("\n")
    blocks = {}
    current = None
    in_services = False
    for line in lines:
        indent = len(line) - len(line.lstrip())
        if line.strip() == "services:":
            in_services = True
            continue
        if in_services and line.strip() and indent <= 4:
            in_services = False
        if in_services and indent == 6 and line.strip().endswith(":"):
            current = line.strip()[:-1]
            blocks[current] = []
        elif in_services and current is not None and indent > 6:
            blocks[current].append(line)
    return {k: "\n".join(v) for k, v in blocks.items()}


def preset_version(root, name):
    """Return the tag of images.lock.json for postgres, else None."""
    if name != "postgres":
        return None
    images = _load(os.path.join(root, "images.lock.json"))
    entry = images.get(name)
    return entry["tag"] if entry else None


def pit_entry(pit, name, no_command, version=None):
    cmd = [pit, "garage", "preset", name, "--format", "services"]
    if no_command:
        cmd.append("--no-command")
    if version:
        cmd += ["--version", version]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError("%s failed: %s" % (" ".join(cmd), result.stderr.strip()))
    text = result.stdout
    start = text.index("services:")
    body = "\n".join(text[start:].split("\n")[2:])
    return parse_services_text(body)


# Differences from the pit output that the bench keeps on purpose.
# opensearch: pit sets ingest.geoip.downloader.enabled, but OpenSearch 2.19 does not know the setting
# and stops at start. The bench leaves it out.


def pit_known_presets(pit):
    """Return the set of preset names of pit, or None when pit does not list them.

    pit prints the names in the error text of an unknown preset.
    """
    result = subprocess.run([pit, "garage", "preset", "none-such"], capture_output=True, text=True)
    m = re.search(r"\(known: ([^)]*)\)", result.stderr + result.stdout)
    if not m:
        return None
    return {name.strip() for name in m.group(1).split(",")}


def check_presets(root=ROOT, pit=None):
    """Compare each preset and command entry of suite S with the output of pit."""
    errors = []
    pit = pit or os.environ.get("PIT") or shutil.which("pit")
    if not pit:
        return ["no pit binary (set PIT or put pit on the PATH)"]
    workflow = os.path.join(root, ".github", "workflows", "suite-services.yml")
    blocks = workflow_service_blocks(workflow)
    known = pit_known_presets(pit)
    for path in sorted(glob.glob(os.path.join(root, "cells", "S", "*", "cell.json"))):
        cell = _load(path)
        name = cell["id"][2:]
        if known is not None and name not in known:
            continue  # pit has no preset for this service, so there is nothing to compare
        variants = [v["id"] for v in cell["variants"]]
        for variant, no_command in (("preset", True), ("command", False)):
            if variant not in variants:
                continue
            key = "%s_%s" % (name, variant)
            if key not in blocks:
                errors.append("workflow has no service %s" % key)
                continue
            try:
                want = pit_entry(pit, name, no_command, preset_version(root, name))
            except RuntimeError as err:
                errors.append(str(err))
                continue
            got = parse_services_text(blocks[key])
            if got["image"] != want["image"]:
                errors.append("%s: image %s differs from pit %s" % (key, got["image"], want["image"]))
            for k, v in want["env"].items():
                if got["env"].get(k) != v:
                    errors.append("%s: env %s differs from pit" % (key, k))
            if sorted(got["tmpfs"]) != sorted(want["tmpfs"]):
                errors.append("%s: --tmpfs folders differ from pit" % key)
            if variant == "command" and got["command"] != want["command"]:
                errors.append("%s: command differs from pit" % key)
    return errors


ALLOWED_LICENSES = {
    "MIT", "BSD-2-Clause", "BSD-3-Clause", "Apache-2.0", "ISC", "PostgreSQL", "MPL-2.0",
}


def parse_upstreams(text):
    """Return the first table rows of UPSTREAMS.md as a dict of cell to (repo, sha, license)."""
    rows = {}
    section = None
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip()
            continue
        if section is not None or not line.startswith("| `"):
            continue
        cols = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
        if len(cols) >= 4:
            rows[cols[0]] = (cols[1], cols[2], cols[3])
    return rows


def parse_suite_p(text):
    """Return the rows of the table in the section "Suite P" of UPSTREAMS.md: id to (repo, sha, license)."""
    rows = {}
    in_section = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_section = line[3:].strip() == "Suite P"
            continue
        if in_section and line.startswith("| `"):
            cols = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
            if len(cols) >= 4:
                rows[cols[0]] = (cols[1], cols[2], cols[3])
    return rows


def parse_section(text, name):
    """Return the rows of the table in the section `name` of UPSTREAMS.md: id to (repo, sha, license)."""
    rows = {}
    in_section = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_section = line[3:].strip() == name
            continue
        if in_section and line.startswith("| `"):
            cols = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
            if len(cols) >= 4:
                rows[cols[0]] = (cols[1], cols[2], cols[3])
    return rows


def check_experiments(root=ROOT):
    """Each row of the section "Suite P experiments" has a pinned upstream in its file pair-x-<id>.yml."""
    errors = []
    path = os.path.join(root, "UPSTREAMS.md")
    if not os.path.exists(path):
        return errors
    with open(path, encoding="utf-8") as handle:
        rows = parse_section(handle.read(), "Suite P experiments")
    for iid, (repo, sha, lic) in rows.items():
        if not re.fullmatch(r"[0-9a-f]{40}", sha):
            errors.append("experiment %s: the pin is not a 40 digit commit" % iid)
        if lic not in ALLOWED_LICENSES:
            errors.append("experiment %s: the license %s is not on the allow list" % (iid, lic))
        name = "pair-x-%s.yml" % iid
        workflow = os.path.join(root, ".github", "workflows", name)
        if not os.path.exists(workflow):
            errors.append("experiment %s: the file %s does not exist" % (iid, name))
            continue
        with open(workflow, encoding="utf-8") as handle:
            lines = [line.strip() for line in handle]
        if lines.count("ref: " + sha) != 2 or lines.count("repository: " + repo) != 2:
            errors.append("%s: repository %s at ref %s must appear 2 times" % (name, repo, sha))
    return errors


def check_pairs(root=ROOT):
    """Each project of pairs/projects.json is in UPSTREAMS.md and in its workflow, with the same pin."""
    errors = []
    path = os.path.join(root, "pairs", "projects.json")
    if not os.path.exists(path):
        return errors
    with open(os.path.join(root, "UPSTREAMS.md"), encoding="utf-8") as handle:
        table = parse_suite_p(handle.read())
    projects = _load(path)
    for p in projects:
        pid = p["id"]
        if not re.fullmatch(r"[0-9a-f]{40}", p.get("sha", "")):
            errors.append("pair %s: the pin is not a 40 digit commit" % pid)
        row = table.get(pid)
        if row is None:
            errors.append("pair %s is not in the Suite P table of UPSTREAMS.md" % pid)
        else:
            repo, sha, lic = row
            if (repo, sha) != (p["repo"], p["sha"]):
                errors.append("pair %s: UPSTREAMS.md differs from projects.json" % pid)
            if lic not in ALLOWED_LICENSES:
                errors.append("pair %s: the license %s is not on the allow list" % (pid, lic))
        workflow = os.path.join(root, ".github", "workflows", p["workflow"])
        if not os.path.exists(workflow):
            errors.append("pair %s: the file %s does not exist" % (pid, p["workflow"]))
            continue
        with open(workflow, encoding="utf-8") as handle:
            count = sum(1 for line in handle if line.strip() == "ref: " + p["sha"])
        if count != 2:
            errors.append("%s: ref: %s appears %d times, expected 2" % (p["workflow"], p["sha"], count))
    for pid in table:
        if pid not in {p["id"] for p in projects}:
            errors.append("UPSTREAMS.md lists pair %s but projects.json does not" % pid)
    errors.extend(check_experiments(root))
    return errors


def check_upstreams(root=ROOT):
    errors = check_pairs(root)
    with open(os.path.join(root, "UPSTREAMS.md"), encoding="utf-8") as handle:
        table = parse_upstreams(handle.read())
    seen = set()
    for path in sorted(glob.glob(os.path.join(root, "cells", "*", "*", "cell.json"))):
        spec = _load(path)
        if spec.get("suite") != "R" and "upstream" not in spec:
            continue
        cid = spec["id"]
        seen.add(cid)
        up = spec.get("upstream")
        if not up:
            errors.append("cell %s has no upstream block" % cid)
            continue
        if not re.fullmatch(r"[0-9a-f]{40}", up.get("sha", "")):
            errors.append("cell %s: the pin is not a 40 digit commit" % cid)
        if up.get("license") not in ALLOWED_LICENSES:
            errors.append("cell %s: the license %s is not on the allow list" % (cid, up.get("license")))
        row = table.get(cid)
        if row is None:
            errors.append("cell %s is not in UPSTREAMS.md" % cid)
        elif row != (up.get("repo"), up.get("sha"), up.get("license")):
            errors.append("cell %s: UPSTREAMS.md differs from cell.json" % cid)
    for cid in table:
        if cid not in seen:
            errors.append("UPSTREAMS.md lists %s but the cell has no folder" % cid)
    return errors


def run(which, root=ROOT):
    funcs = {
        "pins": check_pins,
        "cells": check_cells,
        "presets": check_presets,
        "upstreams": check_upstreams,
    }
    errors = funcs[which](root)
    for e in errors:
        print("check %s: %s" % (which, e))
    if not errors:
        print("check %s: ok" % which)
    return 1 if errors else 0
