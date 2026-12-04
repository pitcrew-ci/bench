# SPDX-License-Identifier: Apache-2.0
"""Run one cell in one job."""
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

from bench import dockervol, fsyncrate, order, otlp, pitenv

VERSION = "0.1.0"
SYNC_KINDS = (
    "fsync",
    "fdatasync",
    "sync",
    "syncfs",
    "msync",
    "sync_file_range",
    "open_sync",
)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def warn(text):
    print("bench: warning: " + text, file=sys.stderr)


def load_lock():
    with open(os.path.join(ROOT, "bench.lock.json"), encoding="utf-8") as handle:
        return json.load(handle)


def count_nosync_calls(directory):
    """Sum the calls of all record files below directory."""
    total = 0
    for rec in glob.glob(os.path.join(directory, "**", "*.rec"), recursive=True):
        with open(rec, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                parts = line.split()
                if len(parts) == 3 and parts[0] in SYNC_KINDS and parts[1].isdigit():
                    total += int(parts[1])
    return total


def has_records(directory):
    return bool(glob.glob(os.path.join(directory, "**", "*.rec"), recursive=True))


def _sudo(args, local):
    """Run a command with sudo -n. A local run goes on after a failure."""
    # A container job runs as root and has no sudo program.
    prefix = [] if os.geteuid() == 0 and not shutil.which("sudo") else ["sudo", "-n"]
    result = subprocess.run(prefix + args, capture_output=True, text=True)
    if result.returncode != 0:
        if local:
            warn("sudo -n %s failed; the run goes on" % " ".join(args))
            return False
        raise RuntimeError("sudo -n %s failed: %s" % (" ".join(args), result.stderr.strip()))
    return True


def _run_hook(path, env, timeout=None, cwd=None):
    """Run a hook script. Return (exit_code, timed_out).

    The wait blocks. A timer kills the process group at the timeout. Thus the
    run time has no polling step.
    """
    proc = subprocess.Popen(["bash", path], env=env, cwd=cwd, start_new_session=True)
    state = {"timed_out": False}
    timer = None
    if timeout is not None:

        def kill():
            state["timed_out"] = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        timer = threading.Timer(timeout, kill)
        timer.daemon = True
        timer.start()
    code = proc.wait()
    if timer is not None:
        timer.cancel()
    if state["timed_out"]:
        return 124, True
    return code, False


# A line of the macOS `mount` program: "/dev/disk4 on /private/tmp/x (hfs, local, nodev)".
MAC_MOUNT = re.compile(r"^(\S+) on (.+) \(([^,)]+)")
# The file system type of a RAM disk of pit: tmpfs on Linux, HFS+ on macOS.
RAM_FSTYPE = {"Linux": "tmpfs", "Darwin": "hfs"}


def ram_fstype():
    return RAM_FSTYPE["Darwin" if pitenv.is_macos() else "Linux"]


def parse_mac_mounts(text):
    """Return (mount point, file system type) pairs from the output of `mount` on macOS."""
    found = []
    for line in text.split("\n"):
        m = MAC_MOUNT.match(line.strip())
        if m:
            found.append((m.group(2), m.group(3).strip()))
    return found


def mac_mounts():
    try:
        result = subprocess.run(["mount"], capture_output=True, text=True)
    except OSError:
        return []
    return parse_mac_mounts(result.stdout) if result.returncode == 0 else []


def mac_mount_fstype(path, mounts):
    """Return the file system type of the mount that holds path, or None."""
    path = os.path.realpath(path)
    best = (-1, None)
    for point, fstype in mounts:
        if path == point or path.startswith(point.rstrip("/") + "/"):
            if len(point) > best[0]:
                best = (len(point), fstype)
    return best[1]


def mac_mounts_below(directory, mounts):
    """Return the mount points below directory. On macOS each one is a RAM disk of an earlier run."""
    directory = os.path.realpath(directory)
    return [point for point, _ in mounts if point.startswith(directory + "/")]


def mount_fstype(path, mountinfo="/proc/self/mountinfo"):
    """Return the file system type of the mount that holds path, or None."""
    if pitenv.is_macos():
        return mac_mount_fstype(path, mac_mounts())
    path = os.path.realpath(path)
    best = (-1, None)
    try:
        with open(mountinfo, encoding="utf-8") as handle:
            for line in handle:
                left, _, right = line.partition(" - ")
                fields = left.split()
                if len(fields) < 5 or not right:
                    continue
                point = fields[4].replace("\\040", " ")
                if path == point or path.startswith(point.rstrip("/") + "/"):
                    if len(point) > best[0]:
                        best = (len(point), right.split()[0])
    except OSError:
        return None
    return best[1]


def tmpfs_mounts_below(directory, mountinfo="/proc/self/mountinfo"):
    """Return the tmpfs mount points below directory."""
    if pitenv.is_macos():
        return mac_mounts_below(directory, mac_mounts())
    directory = os.path.realpath(directory)
    found = []
    try:
        with open(mountinfo, encoding="utf-8") as handle:
            for line in handle:
                left, _, right = line.partition(" - ")
                fields = left.split()
                if len(fields) < 5 or not right:
                    continue
                if right.split()[0] == "tmpfs" and fields[4].startswith(directory + "/"):
                    found.append(fields[4])
    except OSError:
        pass
    return found


def _mount_tmpfs(pit_bin, specs, work, base, local):
    """Mount the tmpfs of a variant with pit. Return the mount points."""
    if not specs:
        return []
    github_env = os.path.join(work, "tmpfs.env")
    open(github_env, "w", encoding="utf-8").close()
    env = pitenv.base_env(work, github_env)
    dirs = []
    cmd = [pit_bin, "undercut", "--profile", "fast", "--nosync", "off"]
    if pitenv.is_macos():
        # pit exits with 0 when it skips a RAM disk. With --strict it exits with 1.
        cmd.append("--strict")
    for spec in specs:
        spec = spec.replace("{work}", work)
        directory = spec.rsplit(":", 1)[0]
        os.makedirs(os.path.dirname(directory), exist_ok=True)
        dirs.append(directory)
        cmd += ["--tmpfs", spec]
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    sys.stderr.write(result.stderr)
    if result.returncode != 0:
        if local:
            warn("tmpfs mount failed; the run goes on")
        else:
            raise RuntimeError("pit undercut --tmpfs failed")
    return dirs


def _unmount(pit_bin, directories, work, local):
    """Remove the tmpfs mounts or RAM disks of a variant. Return the error texts."""
    errors = []
    if not directories:
        return errors
    if pitenv.is_macos():
        # A RAM disk is a device of hdiutil. pit unmounts and detaches it with the
        # records of its revert manifest in the private results folder.
        env = pitenv.base_env(work, os.path.join(work, "tmpfs.env"))
        result = subprocess.run([pit_bin, "undercut", "--revert"], env=env, capture_output=True, text=True)
        sys.stderr.write(result.stderr)
        if result.returncode != 0:
            if local:
                warn("pit undercut --revert failed; the run goes on")
            else:
                errors.append("pit undercut --revert failed")
        return errors
    for directory in reversed(directories):
        try:
            _sudo(["umount", directory], local)
            if os.path.isdir(directory):
                try:
                    os.rmdir(directory)
                except OSError:
                    pass
        except RuntimeError as err:
            errors.append(str(err))
    return errors


def drop_caches(local):
    """Write the dirty pages and drop the page cache (Linux) or purge the disk cache (macOS)."""
    subprocess.run(["sync"], check=False)
    if pitenv.is_macos():
        _sudo(["purge"], local)
    else:
        _sudo(["sh", "-c", "echo 3 > /proc/sys/vm/drop_caches"], local)


def read_metrics(run_dir):
    """Read metrics.txt of a run: one "name value" line for each metric.

    A cell writes it for a number that is not a time, for example the tps of
    pgbench. Return a dict of span attributes.
    """
    path = os.path.join(run_dir, "metrics.txt")
    found = {}
    if not os.path.exists(path):
        return found
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            parts = line.split()
            if len(parts) != 2 or not re.fullmatch(r"[a-z][a-z0-9_]*", parts[0]):
                continue
            try:
                found["pitcrew.bench.metric." + parts[0]] = float(parts[1])
            except ValueError:
                continue
    return found


def _build_schedule(variants, blocks, warmup, seed_text):
    items = []
    if warmup:
        warm = order.mirrored(variants, 1, seed_text + "|warmup")[: len(variants)]
        for item in warm:
            items.append(dict(item, block=0, half=1, warmup=True))
    for item in order.mirrored(variants, blocks, seed_text):
        items.append(dict(item, warmup=False))
    return items


def summarize_outcomes(cell_id, outcomes, allowed=()):
    """Return one summary line for each variant and the variants with no ok run.

    A run counts as ok when its status is ok or expected_fail. A warm-up run is not
    counted. A variant in `allowed` may have no ok run (a known finding).
    """
    counts = {}
    for variant_id, status, warm in outcomes:
        if warm:
            continue
        entry = counts.setdefault(variant_id, {"ok": 0, "failed": 0, "expected_fail": 0})
        entry[status] = entry.get(status, 0) + 1
    lines = []
    empty = []
    for variant_id, entry in counts.items():
        lines.append(
            "bench-summary %s %s: ok=%d failed=%d expected_fail=%d"
            % (cell_id, variant_id, entry["ok"], entry["failed"], entry["expected_fail"])
        )
        if entry["ok"] + entry["expected_fail"] == 0 and variant_id not in allowed:
            empty.append(variant_id)
    return lines, empty


def run_cell(
    cell_dir,
    out_dir,
    campaign,
    window,
    job_index,
    local=False,
    keep_runs=False,
    fsync_seconds=5,
    pit_bin=None,
    only_variants=None,
    blocks=None,
):
    """Run all variants of a cell. Return 0 on success and 1 on a harness error."""
    cell_dir = os.path.abspath(cell_dir)
    out_dir = os.path.abspath(out_dir)
    with open(os.path.join(cell_dir, "cell.json"), encoding="utf-8") as handle:
        cell = json.load(handle)
    variants = cell["variants"]
    if only_variants:
        variants = [v for v in variants if v["id"] in only_variants]
    if cell.get("kind") != "check" and variants[0]["id"] != "off":
        print("bench: the first variant must be off", file=sys.stderr)
        return 1
    if "libnosync" in os.environ.get("LD_PRELOAD", "") or "libnosync" in os.environ.get("DYLD_INSERT_LIBRARIES", ""):
        print("bench: the harness must not run with libnosync", file=sys.stderr)
        return 1
    lock = load_lock()
    # A suite on other runners (suite M on macOS) names its label in BENCH_RUNNER_LABEL.
    runner_label = os.environ.get("BENCH_RUNNER_LABEL") or lock["runner_label"]
    pit_bin = pit_bin or shutil.which("pit")
    if not pit_bin:
        print("bench: no pit binary on the PATH", file=sys.stderr)
        return 1

    os.makedirs(out_dir, exist_ok=True)
    work = os.path.join(out_dir, "work")
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    needs_nosync = any(v.get("nosync") for v in variants)
    captured = {}
    if needs_nosync:
        try:
            captured = pitenv.capture(pit_bin, work)
        except pitenv.PitEnvError as err:
            print("bench: " + str(err), file=sys.stderr)
            return 1

    seed_text = order.seed(campaign, window, cell["id"], job_index)
    names = [v["id"] for v in variants]
    by_id = {v["id"]: v for v in variants}
    warmup = cell.get("warmup", True) and not only_variants
    schedule = _build_schedule(names, blocks or cell.get("blocks", 1), warmup, seed_text)
    expect_fail = set(cell.get("expect_fail", []))

    rate_start = fsyncrate.measure(out_dir, fsync_seconds)
    resource = {
        "service.name": "pitcrew-bench",
        "service.version": VERSION,
        "pitcrew.bench.pit_version": lock["pit_version"],
        "pitcrew.bench.runner_label": runner_label,
        "pitcrew.bench.fsync_rate": rate_start,
    }
    spans_path = os.path.join(out_dir, "bench.otlp.jsonl")
    if os.path.exists(spans_path):
        os.unlink(spans_path)
    base = dict(os.environ)
    status_code = 0
    outcomes = []
    prepare = os.path.join(cell_dir, "prepare.sh")
    if os.path.exists(prepare):
        prep_env = dict(base)
        prep_env.update({"BENCH_CELL_DIR": cell_dir, "BENCH_WORK": work, "BENCH_VARIANT": "prepare"})
        if pit_bin:
            prep_env["BENCH_PIT"] = pit_bin
        if _run_hook(prepare, prep_env, cwd=work)[0] != 0:
            print("bench: prepare.sh failed", file=sys.stderr)
            return 1

    for seq, item in enumerate(schedule, start=1):
        variant = by_id[item["variant"]]
        run_dir = os.path.join(work, "runs", "%03d-%s" % (seq, variant["id"]))
        os.makedirs(run_dir)
        if variant.get("nosync"):
            os.makedirs(os.path.join(run_dir, "nosync"))
        env = pitenv.run_env(base, variant, captured, run_dir)
        env.update(
            {
                "BENCH_VARIANT": variant["id"],
                "BENCH_CELL_DIR": cell_dir,
                "BENCH_WORK": work,
                "BENCH_RUN_DIR": run_dir,
                "BENCH_PIT": pit_bin,
            }
        )
        hooks = {h: os.path.join(cell_dir, h + ".sh") for h in ("up", "run", "stop", "down", "verify")}
        exit_code = 0
        mounts = []
        fstype = None
        start_ns = end_ns = time.time_ns()
        stale = tmpfs_mounts_below(work)
        if stale:
            print("bench: a tmpfs of an earlier run is still mounted: " + ", ".join(stale), file=sys.stderr)
            return 1
        volumes_on = False
        try:
            if variant.get("volumes_tmpfs"):
                if local:
                    warn("volumes_tmpfs needs root and restarts Docker; skipped in a local run")
                else:
                    dockervol.enable()
                    volumes_on = True
            # The tmpfs mounts come before up.sh, so that up.sh can fill them.
            mounts = _mount_tmpfs(pit_bin, variant.get("tmpfs"), work, base, local)
            if os.path.exists(hooks["up"]):
                exit_code, _ = _run_hook(hooks["up"], env, cwd=run_dir)
            data_dir = os.path.join(work, "data")
            if os.path.isdir(data_dir):
                fstype = mount_fstype(data_dir)
                if fstype == ram_fstype() and not variant.get("tmpfs") and exit_code == 0:
                    print("bench: the data folder is on a RAM disk in a variant with no tmpfs", file=sys.stderr)
                    exit_code = 97
                    status_code = 1
            if exit_code == 0:
                drop_caches(local or cell.get("kind") == "check")
                start_ns = time.time_ns()
                t0 = time.monotonic_ns()
                exit_code, _ = _run_hook(hooks["run"], env, timeout=cell.get("timeout_s", 300), cwd=run_dir)
                end_ns = start_ns + (time.monotonic_ns() - t0)
                if exit_code == 0 and os.path.exists(hooks["verify"]):
                    exit_code, _ = _run_hook(hooks["verify"], env, cwd=run_dir)
        except RuntimeError as err:
            print("bench: " + str(err), file=sys.stderr)
            status_code = 1
            exit_code = exit_code or 1
        # Stop the service first, then unmount, then clean up.
        if os.path.exists(hooks["stop"]):
            _run_hook(hooks["stop"], env, cwd=run_dir)
        for text in _unmount(pit_bin, mounts, work, local):
            print("bench: " + text, file=sys.stderr)
            status_code = 1
            exit_code = exit_code or 98
        if os.path.exists(hooks["down"]):
            _run_hook(hooks["down"], env, cwd=run_dir)
        if volumes_on:
            try:
                dockervol.disable()
            except RuntimeError as err:
                print("bench: " + str(err), file=sys.stderr)
                status_code = 1
                exit_code = exit_code or 99

        leak = variant["id"] == "off" and not variant.get("nosync") and has_records(run_dir)
        if exit_code == 0:
            status = "ok"
        elif variant["id"] in expect_fail:
            status = "expected_fail"
        else:
            status = "failed"
        outcomes.append((variant["id"], status, item["warmup"]))
        attributes = {
            "pitcrew.bench.campaign": campaign,
            "pitcrew.bench.window": int(window),
            "pitcrew.bench.suite": cell["suite"],
            "pitcrew.bench.cell": cell["id"],
            "pitcrew.bench.variant": variant["id"],
            "pitcrew.bench.job_index": int(job_index),
            "pitcrew.bench.block": item["block"],
            "pitcrew.bench.half": item["half"],
            "pitcrew.bench.position": item["position"],
            "pitcrew.bench.warmup": item["warmup"],
            "pitcrew.bench.status": status,
            "pitcrew.bench.exit_code": exit_code,
            "pitcrew.bench.nosync_calls": count_nosync_calls(run_dir),
            "pitcrew.bench.data_fstype": fstype or "none",
        }
        attributes.update(read_metrics(run_dir))
        size_file = os.path.join(run_dir, "data_bytes.txt")
        if os.path.exists(size_file):
            try:
                with open(size_file, encoding="utf-8") as handle:
                    attributes["pitcrew.bench.data_bytes"] = int(handle.read().strip())
            except ValueError:
                pass
        otlp.write_run(
            spans_path,
            resource,
            {"start_ns": start_ns, "end_ns": end_ns, "attributes": attributes, "ok": status != "failed"},
        )
        if not keep_runs:
            shutil.rmtree(run_dir, ignore_errors=True)
        if leak:
            print("bench: nosync record in an off run", file=sys.stderr)
            status_code = 1
            break

    lines, empty = summarize_outcomes(cell["id"], outcomes, cell.get("allow_no_ok", []))
    for line in lines:
        print(line)
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as handle:
            handle.write("\n".join(lines) + "\n")
    if empty:
        print("bench: no ok run in variant: " + ", ".join(empty), file=sys.stderr)
        status_code = 1
    rate_end = fsyncrate.measure(out_dir, fsync_seconds)
    job = {
        "campaign": campaign,
        "window": int(window),
        "suite": cell["suite"],
        "cell": cell["id"],
        "job_index": int(job_index),
        "seed": seed_text,
        "order": schedule,
        "runner_label": runner_label,
        "pit_version": lock["pit_version"],
        "image_version": os.environ.get("ImageVersion", "local"),
        "run_id": os.environ.get("GITHUB_RUN_ID", "local"),
        "fsync_rate_start": rate_start,
        "fsync_rate_end": rate_end,
    }
    with open(os.path.join(out_dir, "job.json"), "w", encoding="utf-8") as handle:
        json.dump(job, handle, indent=1)
        handle.write("\n")
    if not keep_runs:
        shutil.rmtree(work, ignore_errors=True)
    return status_code
