# SPDX-License-Identifier: Apache-2.0
"""Build results/runner-index.json (schema pitcrew.runner-index/v1) from raw artifact folders.

The unit is one job. A folder is a job record when it holds census.json (the
census workflow) or job.json (a campaign cell) and, next to it, the results
file pit.otlp.jsonl of pit. Only the fields of the allow-list below are copied.
"""
import json
import os
import random
import re
import statistics
import subprocess
from datetime import datetime, timezone

from bench import stats

SCHEMA = "pitcrew.runner-index/v1"
METHOD = "fsync-4k-5s/v1"
MIN_N_PERCENTILES = 10
MIN_N_COMPARE = 20
MIN_DATES_COMPARE = 2
RESAMPLES = 10000
SEED = 20261203
DAY_SCHEMA = "pitcrew.census-day/v1"
DAY_FILE = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WANTED_LABELS = ["ubuntu-24.04", "ubuntu-24.04-arm", "macos-15", "macos-26", "macos-15-intel"]

# Second allow-list: the only snapshot fields that the index reads.
ALLOWED = {
    "meta": ("runner_arch", "clock_resolution_ms", "start_utc", "image_version"),
    "cpu": ("model", "vendor", "nproc", "isa_level", "lscpu_l3_cache", "lscpu_thread_s_per_core",
            "lscpu_hypervisor_vendor"),
    "memory": ("total_mb", "swap_total_mb"),
    "virt": ("vm", "dmi_sys_vendor", "dmi_product_name"),
    "os": ("kernel_release",),
    "clock": ("clocksource",),
}
FS_FIELDS = ("mount", "fstype", "size_mb")

TEXT = r"[A-Za-z0-9 ().,@:+_/\-]{1,100}"
PATTERNS = {
    "runner_label": r"[a-z0-9][a-z0-9.\-]{0,40}",
    "cpu_model": TEXT,
    "cpu_vendor": r"[A-Za-z0-9 ._\-]{1,40}",
    "isa_level": r"[A-Za-z0-9._\-]{1,20}",
    "l3_cache": r"[A-Za-z0-9 ().,_\-]{1,40}",
    "arch": r"[A-Za-z0-9_\-]{1,12}",
    "hypervisor": r"[A-Za-z0-9 ._\-]{1,40}",
    "dmi_sys_vendor": TEXT,
    "dmi_product_name": TEXT,
    "disk_model": TEXT,
    "disk_driver": r"[A-Za-z0-9_\-]{1,20}",
    "fstype": r"[a-z0-9_\-]{1,20}",
    "kernel_release": r"[0-9][0-9A-Za-z.+_\-]{0,60}",
    "image_version": r"[0-9A-Za-z._\-]{1,40}",
    "clocksource": r"[a-z0-9_\-]{1,20}",
}

# Patterns for rule 4 of the privacy rules. They run on the whole output text.
FORBIDDEN = {
    "IPv4 address": r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b",
    "MAC address": r"\b[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}\b",
    "UUID": r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    "e-mail address": r"[\w.+-]+@[\w-]+\.[\w.-]+",
    "token": r"\b(?:gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,}|AKIA[0-9A-Z]{12,})",
    "local path": r"(?:/home/|/Users/|/srv/|/root/|/runner/|/opt/hostedtoolcache)",
    "host name": r"\b(?:fv-az\d[\w-]*|runner-[a-z0-9]*\d[\w-]*)",
    "time key": r"\"(?:boot_ms|start_ms|start_utc|hostname|serial|vm_key)\"",
}


class PrivacyError(ValueError):
    pass


def check_string(kind, value):
    """Fail when a string does not match the pattern of its field."""
    if not isinstance(value, str) or not re.fullmatch(PATTERNS[kind], value):
        raise PrivacyError("field %s: a value does not match the pattern" % kind)
    return value


def scan_text(text):
    """Fail when the text holds one of the forbidden patterns."""
    for name, pattern in FORBIDDEN.items():
        if re.search(pattern, text):
            raise PrivacyError("the output holds a forbidden pattern: " + name)


def _plain(value):
    for key in ("stringValue", "intValue", "doubleValue", "boolValue"):
        if key in value:
            return value[key]
    if "kvlistValue" in value:
        return {kv["key"]: _plain(kv.get("value", {})) for kv in value["kvlistValue"].get("values", [])}
    if "arrayValue" in value:
        return [_plain(v) for v in value["arrayValue"].get("values", [])]
    return None


def read_snapshot(path):
    """Return the body of the first pitcrew.telemetry.snapshot record, or None."""
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            try:
                data = json.loads(line)
            except ValueError:
                continue
            for rl in data.get("resourceLogs", []):
                for sl in rl.get("scopeLogs", []):
                    for rec in sl.get("logRecords", []):
                        if rec.get("eventName") == "pitcrew.telemetry.snapshot":
                            return _plain(rec.get("body", {}))
    return None


def _int(value):
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _flag(value):
    return value in (True, "true", "1", 1)


def _section(snapshot, name):
    """Copy the allowed fields of one section. Nothing else leaves this function."""
    body = snapshot.get(name) or {}
    return {key: body.get(key) for key in ALLOWED[name]}


def extract(snapshot):
    """Return the allow-listed, checked facts of one snapshot."""
    meta, cpu, mem = _section(snapshot, "meta"), _section(snapshot, "cpu"), _section(snapshot, "memory")
    virt, osd, clock = _section(snapshot, "virt"), _section(snapshot, "os"), _section(snapshot, "clock")
    disk = snapshot.get("disk") or {}
    disks = []
    for device in disk.get("block_devices") or []:
        disks.append({
            "driver": check_string("disk_driver", device.get("driver") or "unknown"),
            "model": check_string("disk_model", (device.get("model") or "unknown").strip() or "unknown"),
            "rotational": _flag(device.get("rotational")),
            "size_mb": _int(device.get("size_mb")),
        })
    disks.sort(key=lambda d: (d["model"], d["driver"], d["size_mb"] or 0))
    root = None
    for fs in disk.get("filesystems") or []:
        fs = {k: fs.get(k) for k in FS_FIELDS}
        if fs["mount"] in ("/", "root"):
            root = {"fstype": check_string("fstype", fs["fstype"]), "size_mb": _int(fs["size_mb"])}
            break
    nproc = _int(cpu["nproc"])
    total_mb = _int(mem["total_mb"])
    if not nproc or not total_mb:
        raise ValueError("no CPU count or memory size")
    dmi = None
    if virt["dmi_sys_vendor"] or virt["dmi_product_name"]:
        dmi = {
            "sys_vendor": check_string("dmi_sys_vendor", virt["dmi_sys_vendor"] or "unknown"),
            "product_name": check_string("dmi_product_name", virt["dmi_product_name"] or "unknown"),
        }
    hypervisor = cpu["lscpu_hypervisor_vendor"] or virt["vm"] or "none"
    return {
        "arch": check_string("arch", meta["runner_arch"] or "unknown"),
        "cpu": {
            "model": check_string("cpu_model", (cpu["model"] or "").strip()),
            "vendor": check_string("cpu_vendor", cpu["vendor"] or "unknown"),
            "count": nproc,
            "isa_level": check_string("isa_level", cpu["isa_level"] or "unknown"),
            "l3_cache": check_string("l3_cache", cpu["lscpu_l3_cache"] or "unknown"),
            "threads_per_core": _int(cpu["lscpu_thread_s_per_core"]),
        },
        "memory_gib": max(1, round(total_mb / 1024)),
        "swap_mb": _int(mem["swap_total_mb"]) or 0,
        "disks": disks,
        "root_fs": root,
        "hypervisor": check_string("hypervisor", hypervisor),
        "dmi": dmi,
        "kernel_release": check_string("kernel_release", osd["kernel_release"] or ""),
        "clock_resolution_ms": _int(meta["clock_resolution_ms"]),
        "clocksource": check_string("clocksource", clock["clocksource"] or "unknown"),
        "image_version": meta["image_version"],
        "date": (meta["start_utc"] or "")[:10] or None,
    }


def _slug(text):
    text = re.sub(r"@.*", "", text.lower())
    text = re.sub(r"\((?:r|tm)\)", "", text)
    text = re.sub(r"\b\d+-core\b", "", text)
    drop = ("amd", "intel", "processor", "cpu", "core")
    words = [w for w in re.split(r"[^a-z0-9]+", text) if w and w not in drop]
    return "-".join(words) or "unknown"


def host_key(label, facts):
    """The host type: label, CPU model, CPU count, memory, disk models with driver, hypervisor."""
    disks = tuple(sorted({(d["model"], d["driver"]) for d in facts["disks"]}))
    return (label, facts["cpu"]["model"], facts["cpu"]["count"], facts["memory_gib"], disks, facts["hypervisor"])


def _slug_of(key):
    label, model, count, gib, disks, _hyper = key
    models = "+".join(sorted({_slug(m) for m, _d in disks})) or "no-disk"
    return "%s/%s/%dc/%dg/%s" % (label, _slug(model), count, gib, models)


def _load(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def find_units(dirs):
    """Yield (record, kind, folder) for each census.json or job.json below the folders."""
    for top in dirs:
        for dirpath, subdirs, files in os.walk(top):
            subdirs.sort()
            for name, kind in (("census.json", "census"), ("job.json", "bench")):
                if name in files:
                    yield _load(os.path.join(dirpath, name)), kind, dirpath
                    break
            else:
                for name in sorted(files):
                    if DAY_FILE.match(name):
                        record = _load(os.path.join(dirpath, name))
                        if record.get("schema") == DAY_SCHEMA:
                            yield record, "day", dirpath


def _date_of(value):
    if isinstance(value, str) and re.match(r"\d{4}-\d{2}-\d{2}", value):
        return value[:10]
    return None


def collect(dirs):
    """Read the folders. Return (units, sources, skipped) with one unit for each job."""
    units, seen, sources, skipped = [], set(), {}, {}

    def skip(source, label, reason, count=1):
        key = (source, label, reason)
        skipped[key] = skipped.get(key, 0) + count

    for record, kind, folder in find_units(dirs):
        if kind == "day":
            _expand_day(record, units, seen, sources, skip)
            continue
        run_id = str(record.get("run_id", "local"))
        campaign = "census" if kind == "census" else str(record.get("campaign", "unknown"))
        window = None if kind == "census" else record.get("window")
        source = (campaign, window, run_id)
        entry = sources.setdefault(source, {"artifacts": 0, "jobs": 0, "pit": set(), "probe": set(), "date": None})
        entry["artifacts"] += 1
        entry["date"] = entry["date"] or _date_of(record.get("date"))
        label = record.get("runner_label")
        snapshot = read_snapshot(os.path.join(folder, "pit.otlp.jsonl"))
        if snapshot is None:
            skip(source, label, "no snapshot")
            continue
        if kind == "census":
            unit_key = ("census", run_id, str(record.get("run_attempt", "1")), str(record.get("job_index")))
            rate = record.get("fsync_rate")
        else:
            # The VM key counts the jobs. The index file does not hold it.
            cpu_model = (snapshot.get("cpu") or {}).get("model")
            unit_key = ("bench", run_id, str((snapshot.get("timing") or {}).get("boot_ms")), cpu_model)
            rate = record.get("fsync_rate_start")
        if unit_key in seen:
            skip(source, label, "same job again")
            continue
        try:
            check_string("runner_label", label)
            facts = extract(snapshot)
        except PrivacyError:
            raise
        except ValueError as error:
            skip(source, label, str(error))
            continue
        seen.add(unit_key)
        if not isinstance(rate, (int, float)) or isinstance(rate, bool) or rate <= 0:
            rate = None
        image = record.get("image_version")
        if image in (None, "unknown", "local"):
            image = None
        facts["image_version"] = check_string("image_version", facts["image_version"] or image or "unknown")
        facts["date"] = _date_of(record.get("date")) or facts["date"]
        if facts["date"] is None:
            skip(source, label, "no date")
            continue
        entry["jobs"] += 1
        entry["pit"].add(str(record.get("pit_version")))
        entry["probe"].add(str((snapshot.get("meta") or {}).get("probe_version")))
        units.append({"label": label, "run_id": run_id, "facts": facts, "rate": rate, "source": source})
    return units, sources, skipped


def _expand_day(record, units, seen, sources, skip):
    """Turn a daily record back into units. The record holds the checked facts and the rates only."""
    for run in record.get("runs", []):
        source = ("census", None, str(run["run_id"]))
        key = ("day", record["date"], source)
        if key in seen:
            continue
        seen.add(key)
        entry = sources.setdefault(source, {"artifacts": 0, "jobs": 0, "pit": set(), "probe": set(), "date": None})
        entry["artifacts"] += run.get("artifacts", 0)
        entry["date"] = record["date"]
        entry["pit"].update(run.get("pit_versions", []))
        entry["probe"].update(run.get("probe_versions", []))
        for item in run.get("skipped", []):
            skip(source, item["runner_label"], item["reason"], item["count"])
    for item in record.get("entries", []):
        source = ("census", None, str(item["run_id"]))
        facts = dict(item["facts"])
        facts["date"] = record["date"]
        rates = item.get("rates", [])
        for number in range(item["jobs"]):
            rate = rates[number] if number < len(rates) else None
            units.append({"label": item["runner_label"], "run_id": str(item["run_id"]), "facts": facts,
                          "rate": rate, "source": source})
        sources[source]["jobs"] += item["jobs"]


def day_records(dirs):
    """Return {date: record}: the checked facts of each host type of each run, with the raw rates.

    The record has no time finer than the day and no job rows. Runs of one day
    that are already in an older record stay when the artifacts have expired.
    """
    units, sources, skipped = collect(dirs)
    days = {}

    def day(date):
        return days.setdefault(date, {"schema": DAY_SCHEMA, "date": date, "runs": [], "entries": []})

    for source, info in sorted(sources.items(), key=lambda kv: kv[0][2]):
        mine = [u for u in units if u["source"] == source]
        date = info["date"] or (mine[0]["facts"]["date"] if mine else None)
        if date is None:
            continue
        day(date)["runs"].append({
            "run_id": source[2], "artifacts": info["artifacts"], "jobs": info["jobs"],
            "pit_versions": sorted(info["pit"]), "probe_versions": sorted(info["probe"]),
            "skipped": [{"runner_label": l, "reason": r, "count": c}
                        for (s, l, r), c in sorted(skipped.items(), key=lambda kv: str(kv[0])) if s == source],
        })
    groups = {}
    for u in units:
        key = (u["facts"]["date"], u["run_id"], host_key(u["label"], u["facts"]))
        groups.setdefault(key, []).append(u)
    for (date, run_id, _key), group in sorted(groups.items(), key=lambda kv: json.dumps(kv[0])):
        facts = {k: v for k, v in group[0]["facts"].items() if k != "date"}
        day(date)["entries"].append({
            "run_id": run_id, "runner_label": group[0]["label"], "jobs": len(group), "facts": facts,
            "rates": sorted(round(u["rate"], 1) for u in group if u["rate"] is not None),
        })
    return days


def write_day_records(dirs, out_dir):
    """Write one file for each day. Merge with an existing file: a run that has no new artifacts stays."""
    os.makedirs(out_dir, exist_ok=True)
    written = []
    for date, record in sorted(day_records(dirs).items()):
        path = os.path.join(out_dir, date + ".json")
        if os.path.exists(path):
            old = _load(path)
            new_ids = {r["run_id"] for r in record["runs"]}
            record["runs"] += [r for r in old.get("runs", []) if r["run_id"] not in new_ids]
            record["entries"] += [e for e in old.get("entries", []) if e["run_id"] not in new_ids]
            record["runs"].sort(key=lambda r: r["run_id"])
        text = json.dumps(record, indent=1) + "\n"
        scan_text(text)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        written.append(path)
    return written


def _stat(values, p):
    return round(stats.percentile(values, p), 1)


def fsync_metric(units):
    values = sorted(u["rate"] for u in units if u["rate"] is not None)
    n = len(values)
    return {
        "label": "measured", "unit": "calls/s", "method": METHOD, "n": n,
        "min": round(values[0], 1) if n else None,
        "p50": _stat(values, 50) if n >= MIN_N_PERCENTILES else None,
        "p95": _stat(values, 95) if n >= MIN_N_PERCENTILES else None,
        "max": round(values[-1], 1) if n else None,
        "run_ids": sorted({u["run_id"] for u in units if u["rate"] is not None}),
    }


def _ratio_ci(base, other, resamples, seed):
    rng = random.Random(seed)
    ratios = []
    for _ in range(resamples):
        b = statistics.median(base[rng.randrange(len(base))] for _ in base)
        o = statistics.median(other[rng.randrange(len(other))] for _ in other)
        ratios.append(o / b)
    return stats.percentile(ratios, 2.5), stats.percentile(ratios, 97.5)


def comparison(base_id, base_units, other_id, other_units, resamples=RESAMPLES, seed=SEED):
    base = [u["rate"] for u in base_units if u["rate"] is not None]
    other = [u["rate"] for u in other_units if u["rate"] is not None]
    dates = {u["facts"]["date"] for u in base_units + other_units}
    entry = {
        "metric": "fsync_rate", "base": base_id, "other": other_id, "label": "derived",
        "ratio_p50": None, "ci95": None, "n_base": len(base), "n_other": len(other),
        "verdict": "not measured",
    }
    if len(base) < MIN_N_COMPARE or len(other) < MIN_N_COMPARE or len(dates) < MIN_DATES_COMPARE:
        return entry
    low, high = _ratio_ci(base, other, resamples, seed)
    entry["ratio_p50"] = round(statistics.median(other) / statistics.median(base), 3)
    entry["ci95"] = [round(low, 3), round(high, 3)]
    if low > 1:
        entry["verdict"] = "faster"
    elif high < 1:
        entry["verdict"] = "slower"
    else:
        entry["verdict"] = "no clear difference"
    return entry


def _first_last(dates):
    return {"date_first": min(dates), "date_last": max(dates)}


def _host_type(ident, key, units, label_jobs, runs_total):
    facts = units[0]["facts"]
    by_run = {}
    for u in units:
        by_run[u["run_id"]] = by_run.get(u["run_id"], 0) + 1
    metric = fsync_metric(units)
    seen = {"jobs": len(units), "share": round(len(units) / label_jobs, 4)}
    seen.update(_first_last([u["facts"]["date"] for u in units]))
    seen["by_source"] = [{"run_id": r, "jobs": by_run[r], "of": runs_total[r]} for r in sorted(by_run)]
    resolutions = {u["facts"]["clock_resolution_ms"] for u in units} - {None}
    return {
        "id": ident,
        "arch": facts["arch"],
        "cpu": facts["cpu"],
        "memory_gib": key[3],
        "swap_mb": sorted({u["facts"]["swap_mb"] for u in units}),
        "disks": facts["disks"],
        "root_fs": facts["root_fs"],
        "hypervisor": facts["hypervisor"],
        "dmi": facts["dmi"],
        "kernel_releases": sorted({u["facts"]["kernel_release"] for u in units}),
        "clock": {
            "resolution_ms": sorted(resolutions),
            "clocksource": sorted({u["facts"]["clocksource"] for u in units}),
        },
        "seen": seen,
        "metrics": {
            "fsync_rate": metric,
            "fsync_call_ms": {
                "label": "derived", "formula": "1000 / fsync_rate.p50",
                "value": round(1000 / metric["p50"], 4) if metric["p50"] else None,
            },
        },
    }


def _label_entry(label, mine):
    groups = {}
    for u in mine:
        groups.setdefault(host_key(label, u["facts"]), []).append(u)
    runs_total = {}
    for u in mine:
        runs_total[u["run_id"]] = runs_total.get(u["run_id"], 0) + 1
    ids, used = {}, set()
    for key in sorted(groups, key=lambda k: json.dumps(k)):
        base_id, n, ident = _slug_of(key), 1, _slug_of(key)
        while ident in used:
            n += 1
            ident = "%s-%d" % (base_id, n)
        used.add(ident)
        ids[key] = ident
    types = [_host_type(ids[k], k, g, len(mine), runs_total) for k, g in groups.items()]
    types.sort(key=lambda t: (-t["seen"]["jobs"], t["id"]))
    by_id = {ids[k]: g for k, g in groups.items()}
    comps = [comparison(types[0]["id"], by_id[types[0]["id"]], t["id"], by_id[t["id"]]) for t in types[1:]]
    images = {}
    for u in mine:
        version = u["facts"]["image_version"]
        images[version] = images.get(version, 0) + 1
    entry = {"runner_label": label, "jobs": len(mine)}
    entry.update(_first_last([u["facts"]["date"] for u in mine]))
    entry.update({"image_versions": dict(sorted(images.items())), "host_types": types, "comparisons": comps})
    return entry


def build(dirs, generated_at=None, bench_commit=None, repo=None):
    repo = repo or os.environ.get("GITHUB_REPOSITORY", "pitcrew-ci/bench")
    units, sources, skipped = collect(dirs)
    entries = [_label_entry(label, [u for u in units if u["label"] == label])
               for label in sorted({u["label"] for u in units})]
    labels = [e for e in entries if not e["runner_label"].startswith("macos")]
    macos = [e for e in entries if e["runner_label"].startswith("macos")]
    no_snapshot = {}
    for (_s, label, reason), count in skipped.items():
        if reason == "no snapshot":
            no_snapshot[label] = no_snapshot.get(label, 0) + count
    src_list = []
    for source in sorted(sources, key=lambda s: (s[0], str(s[1]), s[2])):
        campaign, window, run_id = source
        info = sources[source]
        dates = [u["facts"]["date"] for u in units if u["source"] == source]
        src_list.append({
            "campaign": campaign, "window": window, "run_id": run_id,
            "run_url": "https://github.com/%s/actions/runs/%s" % (repo, run_id),
            "date_first": min(dates) if dates else None, "date_last": max(dates) if dates else None,
            "pit_versions": sorted(info["pit"]), "probe_versions": sorted(info["probe"]),
            "artifacts": info["artifacts"], "jobs": info["jobs"],
            "skipped": [{"runner_label": l, "reason": r, "count": c}
                        for (s, l, r), c in sorted(skipped.items(), key=lambda kv: str(kv[0])) if s == source],
        })
    covered = {entry["runner_label"] for entry in entries}
    return {
        "schema": SCHEMA,
        "generated_at": generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "bench_commit": bench_commit if bench_commit is not None else _git_head(),
        "sources": src_list,
        "labels": labels,
        "macos": {
            "note": "macOS fsync does not flush to the disk (no F_FULLFSYNC). "
                    "These rates are not comparable with Linux rates.",
            "labels": macos,
        },
        "no_snapshot": [{"runner_label": l, "jobs": c} for l, c in sorted(no_snapshot.items())],
        "not_measured": [name for name in WANTED_LABELS if name not in covered],
    }


def _git_head():
    sha = os.environ.get("GITHUB_SHA")
    if sha:
        return sha
    try:
        return subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def write(dirs, out_path, **kwargs):
    """Build the index, scan the text, and write the file. A failed check writes nothing."""
    text = json.dumps(build(dirs, **kwargs), indent=1) + "\n"
    scan_text(text)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(text)
