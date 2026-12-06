# SPDX-License-Identifier: Apache-2.0
"""Build results/runner-index.json (schema pitcrew.runner-index/v1) from raw artifact folders.

The unit is one job. A folder is a job record when it holds census.json (the
census workflow) or job.json (a campaign cell) and, next to it, the results
file pit.otlp.jsonl of pit. Only the fields of the allow-list below are copied.

A census run belongs to one day: the UTC date of the run creation. The file
run.json (scripts/collect-census.sh) gives that date. The file plan.json (the
plan job of census.yml) gives the expected job count of each label. The daily
records in results/census keep the census data after the artifacts expire.
"""
import json
import math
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
PLAN_SCHEMA = "pitcrew.census-plan/v1"
RUN_SCHEMA = "pitcrew.census-run/v1"
DAY_FILE = re.compile(r"^\d{4}-\d{2}-\d{2}\.json$")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WANTED_LABELS = ["ubuntu-24.04", "ubuntu-24.04-arm", "ubuntu-26.04", "ubuntu-26.04-arm",
                 "macos-15", "macos-26", "macos-15-intel"]
MACOS_NOTE = ("macOS fsync does not flush to the disk (no F_FULLFSYNC). "
              "These rates are not comparable with Linux rates.")
CALL_FORMULA = "1000 / fsync_rate.p50"
REASONS = ("no snapshot", "bad snapshot", "no date", "same job again")
VERDICTS = ("faster", "slower", "no clear difference", "not measured")
# The facts that are not a part of the host type key. The index keeps each value with a count.
VALUE_FIELDS = ("arch", "cpu", "swap_mb", "disks", "root_fs", "dmi", "kernel_release",
                "clock_resolution_ms", "clocksource", "image_version")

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


def _one_of(words):
    return "|".join(re.escape(word) for word in words)


TEXT = r"[A-Za-z0-9 ().,@:+_/\-]{1,100}"
PATTERNS = {
    "runner_label": _one_of(WANTED_LABELS),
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
    "image_version": r"\d{8}(?:\.\d{1,6}){1,3}|unknown",
    "clocksource": r"[a-z0-9_\-]{1,20}",
    "run_id": r"\d{1,20}",
    "pit_version": r"\d{1,4}\.\d{1,4}\.\d{1,4}(?:-[0-9A-Za-z.]{1,20})?",
    "probe_version": r"\d{1,3}",
    "campaign": r"[a-z0-9][a-z0-9.\-]{0,60}",
    "date": r"\d{4}-[01]\d-[0-3]\d",
    "host_type_id": r"[a-z0-9][a-z0-9./+\-]{0,200}",
    "run_url": r"https://github\.com/[A-Za-z0-9_.\-]{1,100}/[A-Za-z0-9_.\-]{1,100}/actions/runs/\d{1,20}",
    "generated_at": r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z",
    "bench_commit": r"[0-9a-f]{7,40}",
    "reason": _one_of(REASONS),
    "status": r"ok|no artifact",
    "verdict": _one_of(VERDICTS),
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


def check_int(kind, value, low, high):
    """Return a whole number from low to high. Fail for each other value (a digit string is accepted).

    The range stops a number that can hold a time, for example an epoch time in ms.
    """
    if isinstance(value, str) and re.fullmatch(r"\d{1,9}", value):
        value = int(value)
    if isinstance(value, bool) or not isinstance(value, int):
        raise PrivacyError("field %s: a value is not a whole number" % kind)
    if not low <= value <= high:
        raise PrivacyError("field %s: a value is out of range" % kind)
    return value


def scan_text(text):
    """Fail when the text holds one of the forbidden patterns."""
    for name, pattern in FORBIDDEN.items():
        if re.search(pattern, text):
            raise PrivacyError("the output holds a forbidden pattern: " + name)


# Fail-closed check of a full document. Each leaf has a path such as
# "labels[].host_types[].cpu.model". A leaf with no entry in the spec fails.
# A string leaf must match the pattern of its entry. A dict key must be a plain name.
class Field:
    def __init__(self, pattern=None, *types, low=None, high=None):
        self.pattern = re.compile(pattern) if pattern else None
        self.types = set(types)
        self.low, self.high = low, high
        if self.types & {"int", "num"} and (low is None or high is None):
            raise ValueError("a number field needs a range")

    def _in_range(self, value):
        return self.low <= value <= self.high

    def accepts(self, value):
        if value is None:
            return "null" in self.types
        if isinstance(value, bool):
            return "bool" in self.types
        if isinstance(value, int):
            return bool(self.types & {"int", "num"}) and self._in_range(value)
        if isinstance(value, float):
            return "num" in self.types and math.isfinite(value) and self._in_range(value)
        if isinstance(value, str):
            return self.pattern is not None and self.pattern.fullmatch(value) is not None
        return False


def S(kind, *types):
    return Field(PATTERNS[kind], *types)


def T(*types, low=None, high=None):
    return Field(None, *types, low=low, high=high)


# Ranges of the number fields. No range admits a time in seconds or in ms since 1970.
MAX_COUNT = 1000000
MAX_JOB_INDEX = 999


def COUNT(*more):
    return T("int", *more, low=0, high=MAX_COUNT)


def SIZE_MB(*more):
    return T("int", *more, low=0, high=10 ** 9)


def RATE(*more):
    return T("num", *more, low=0, high=10 ** 7)


def RATIO(*more):
    return T("num", *more, low=0, high=10 ** 4)


def EXACT(text):
    return Field(re.escape(text))


KEY = re.compile(r"[a-z][a-z0-9_]{0,40}")


def _walk(value, path, spec, maps, where):
    if isinstance(value, dict):
        if path in maps:
            for key, item in value.items():
                if not re.fullmatch(PATTERNS[maps[path]], key):
                    raise PrivacyError("%s: a key of %s does not match the pattern" % (where, path))
                _walk(item, path + "{}", spec, maps, where)
            return
        for key, item in value.items():
            if not isinstance(key, str) or not KEY.fullmatch(key):
                raise PrivacyError("%s: a key below %s is not a plain name" % (where, path or "the top"))
            _walk(item, path + "." + key if path else key, spec, maps, where)
        return
    if isinstance(value, list):
        for item in value:
            _walk(item, path + "[]", spec, maps, where)
        return
    field = spec.get(path)
    if field is None:
        raise PrivacyError("%s: the field %s has no allow-pattern" % (where, path))
    if not field.accepts(value):
        raise PrivacyError("%s: field %s: a value does not match the pattern" % (where, path))


def _prefix(prefix, spec):
    return {prefix + key: field for key, field in spec.items()}


FACT_SPEC = {
    "arch": S("arch"),
    "cpu.model": S("cpu_model"),
    "cpu.vendor": S("cpu_vendor"),
    "cpu.count": T("int", low=1, high=4096),
    "cpu.isa_level": S("isa_level"),
    "cpu.l3_cache": S("l3_cache"),
    "cpu.threads_per_core": T("int", "null", low=1, high=64),
    "memory_gib": T("int", low=1, high=10 ** 5),
    "swap_mb": SIZE_MB(),
    "disks[].driver": S("disk_driver"),
    "disks[].model": S("disk_model"),
    "disks[].rotational": T("bool"),
    "disks[].size_mb": SIZE_MB("null"),
    "root_fs": T("null"),
    "root_fs.fstype": S("fstype"),
    "root_fs.size_mb": SIZE_MB("null"),
    "hypervisor": S("hypervisor"),
    "dmi": T("null"),
    "dmi.sys_vendor": S("dmi_sys_vendor"),
    "dmi.product_name": S("dmi_product_name"),
    "kernel_release": S("kernel_release"),
    "clock_resolution_ms": T("int", "null", low=0, high=1000),
    "clocksource": S("clocksource"),
    "image_version": S("image_version"),
}


def _fact_field(key):
    return re.split(r"[.\[]", key, maxsplit=1)[0]


DAY_SPEC = {
    "schema": EXACT(DAY_SCHEMA),
    "date": S("date"),
    "runs[].run_id": S("run_id"),
    "runs[].status": S("status"),
    "runs[].pit_versions[]": S("pit_version"),
    "runs[].probe_versions[]": S("probe_version"),
    "runs[].labels[].runner_label": S("runner_label"),
    "runs[].labels[].jobs_expected": COUNT("null"),
    "runs[].labels[].jobs_received": COUNT(),
    "runs[].labels[].jobs_missing": COUNT("null"),
    "runs[].hosts[].runner_label": S("runner_label"),
    "runs[].hosts[].jobs": COUNT(),
    "runs[].hosts[].rates[]": RATE(),
    "runs[].skipped[].runner_label": S("runner_label"),
    "runs[].skipped[].reason": S("reason"),
    "runs[].skipped[].jobs": COUNT(),
}
DAY_SPEC.update(_prefix("runs[].hosts[].facts.", FACT_SPEC))

HOST_SPEC = {key: field for key, field in FACT_SPEC.items()
             if _fact_field(key) in ("arch", "cpu", "memory_gib", "disks", "root_fs", "hypervisor", "dmi")}
HOST_SPEC.update({
    "id": S("host_type_id"),
    "swap_mb[]": SIZE_MB(),
    "kernel_releases[]": S("kernel_release"),
    "clock.resolution_ms[]": T("int", low=0, high=1000),
    "clock.clocksource[]": S("clocksource"),
    "seen.jobs": COUNT(),
    "seen.share": T("num", low=0, high=1),
    "seen.date_first": S("date"),
    "seen.date_last": S("date"),
    "seen.by_source[].run_id": S("run_id"),
    "seen.by_source[].jobs": COUNT(),
    "seen.by_source[].of": COUNT(),
    "metrics.fsync_rate.label": EXACT("measured"),
    "metrics.fsync_rate.unit": EXACT("calls/s"),
    "metrics.fsync_rate.method": EXACT(METHOD),
    "metrics.fsync_rate.n": COUNT(),
    "metrics.fsync_rate.min": RATE("null"),
    "metrics.fsync_rate.p50": RATE("null"),
    "metrics.fsync_rate.p95": RATE("null"),
    "metrics.fsync_rate.max": RATE("null"),
    "metrics.fsync_rate.run_ids[]": S("run_id"),
    "metrics.fsync_call_ms.label": EXACT("derived"),
    "metrics.fsync_call_ms.formula": EXACT(CALL_FORMULA),
    "metrics.fsync_call_ms.value": RATIO("null"),
})
for _name in VALUE_FIELDS:
    HOST_SPEC["values.%s[].jobs" % _name] = COUNT()
    for _key, _field in FACT_SPEC.items():
        if _fact_field(_key) == _name:
            HOST_SPEC["values.%s[].value%s" % (_name, _key[len(_name):])] = _field

LABEL_SPEC = {
    "runner_label": S("runner_label"),
    "jobs": COUNT(),
    "jobs_expected": COUNT("null"),
    "jobs_missing": COUNT("null"),
    "date_first": S("date"),
    "date_last": S("date"),
    "image_versions{}": COUNT(),
    "comparisons[].metric": EXACT("fsync_rate"),
    "comparisons[].base": S("host_type_id"),
    "comparisons[].other": S("host_type_id"),
    "comparisons[].label": EXACT("derived"),
    "comparisons[].ratio_p50": RATIO("null"),
    "comparisons[].ci95": T("null"),
    "comparisons[].ci95[]": RATIO(),
    "comparisons[].n_base": COUNT(),
    "comparisons[].n_other": COUNT(),
    "comparisons[].verdict": S("verdict"),
}
LABEL_SPEC.update(_prefix("host_types[].", HOST_SPEC))

INDEX_SPEC = {
    "schema": EXACT(SCHEMA),
    "generated_at": S("generated_at"),
    "bench_commit": S("bench_commit", "null"),
    "sources[].campaign": S("campaign"),
    "sources[].window": T("int", "null", low=0, high=MAX_JOB_INDEX),
    "sources[].run_id": S("run_id"),
    "sources[].run_url": S("run_url"),
    "sources[].status": S("status"),
    "sources[].date_first": S("date", "null"),
    "sources[].date_last": S("date", "null"),
    "sources[].pit_versions[]": S("pit_version"),
    "sources[].probe_versions[]": S("probe_version"),
    "sources[].artifacts": COUNT(),
    "sources[].jobs": COUNT(),
    "sources[].jobs_expected": COUNT("null"),
    "sources[].jobs_missing": COUNT("null"),
    "sources[].skipped[].runner_label": S("runner_label"),
    "sources[].skipped[].reason": S("reason"),
    "sources[].skipped[].count": COUNT(),
    "macos.note": EXACT(MACOS_NOTE),
    "no_snapshot[].runner_label": S("runner_label"),
    "no_snapshot[].jobs": COUNT(),
    "not_measured[]": S("runner_label"),
    "coverage[].runner_label": S("runner_label"),
    "coverage[].jobs_expected": COUNT(),
    "coverage[].jobs_received": COUNT(),
    "coverage[].jobs_missing": COUNT(),
}
INDEX_SPEC.update(_prefix("labels[].", LABEL_SPEC))
INDEX_SPEC.update(_prefix("macos.labels[].", LABEL_SPEC))
INDEX_MAPS = {"labels[].image_versions": "image_version", "macos.labels[].image_versions": "image_version"}


def validate_day(record, where="day record"):
    """Fail when a field of a daily record has no allow-pattern or does not match it."""
    _walk(record, "", DAY_SPEC, {}, where)


def validate_index(index):
    """Fail when a field of the index has no allow-pattern or does not match it."""
    _walk(index, "", INDEX_SPEC, INDEX_MAPS, "runner index")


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
    image = meta["image_version"]
    date = meta["start_utc"]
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
        "image_version": check_string("image_version", image) if image else None,
        "date": check_string("date", str(date)[:10]) if date else None,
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


RECORD_FILES = (("census.json", "census"), ("job.json", "bench"), ("plan.json", "plan"), ("run.json", "run"))


def find_units(dirs):
    """Yield (record, kind, folder) for each record file below the folders.

    The kinds are census (census.json), bench (job.json), plan (plan.json),
    run (run.json) and day (a daily record YYYY-MM-DD.json).
    """
    for top in dirs:
        for dirpath, subdirs, files in os.walk(top):
            subdirs.sort()
            found = False
            for name, kind in RECORD_FILES:
                if name in files:
                    yield _load(os.path.join(dirpath, name)), kind, dirpath
                    found = True
            if found:
                continue
            for name in sorted(files):
                if DAY_FILE.match(name):
                    record = _load(os.path.join(dirpath, name))
                    if record.get("schema") == DAY_SCHEMA:
                        yield record, "day", dirpath


def _image(facts, record):
    image = record.get("image_version")
    if image in (None, "unknown", "local"):
        image = None
    return check_string("image_version", facts["image_version"] or image or "unknown")


def _rate(value, method):
    """The raw fsync rate, rounded to 0.1. A record of another method gives no rate."""
    if method != METHOD:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not value > 0:
        return None
    return round(float(value), 1)


def _probe(snapshot):
    value = (snapshot.get("meta") or {}).get("probe_version")
    return None if value is None else check_string("probe_version", str(value))


def _census_job(record, folder):
    """Return (run_id, job index, job) for one census.json. A skipped job has no facts."""
    run_id = check_string("run_id", str(record.get("run_id")))
    job = {
        "label": check_string("runner_label", record.get("runner_label")),
        "attempt": check_int("run_attempt", record.get("run_attempt", "1"), 1, 99),
        "date": check_string("date", record.get("date")),
        "pit": check_string("pit_version", record.get("pit_version")),
        "probe": None, "facts": None, "rate": None, "skip": None,
    }
    index = check_int("job_index", record.get("job_index"), 0, MAX_JOB_INDEX)
    snapshot = read_snapshot(os.path.join(folder, "pit.otlp.jsonl"))
    if snapshot is None:
        job["skip"] = "no snapshot"
        return run_id, index, job
    try:
        facts = extract(snapshot)
    except PrivacyError:
        raise
    except ValueError:
        job["skip"] = "bad snapshot"
        return run_id, index, job
    del facts["date"]
    facts["image_version"] = _image(facts, record)
    job["facts"] = facts
    job["probe"] = _probe(snapshot)
    job["rate"] = _rate(record.get("fsync_rate"), record.get("fsync_method", METHOD))
    return run_id, index, job


def _plan(record):
    expected = {}
    for item in record.get("jobs_expected") or []:
        label = check_string("runner_label", item.get("runner_label"))
        expected[label] = expected.get(label, 0) + check_int("jobs", item.get("jobs"), 0, MAX_JOB_INDEX)
    return check_string("run_id", str(record.get("run_id"))), expected


def _new_run():
    return {"date": None, "expected": None, "pit": set(), "probe": set(), "jobs": []}


def _put_job(jobs, index, job):
    """Remove duplicates of the new artifacts by job index. The later attempt wins.

    The job index stays in memory. The daily record does not hold it: with the run ID,
    the index names one GitHub job, and the API gives the times of that job to the second.
    """
    old = jobs.get(index)
    if old is None or job["attempt"] >= old["attempt"]:
        jobs[index] = job


def _stored_job(label, date, facts, rate, skip):
    return {"label": label, "attempt": 0, "date": date, "pit": None, "probe": None, "facts": facts,
            "rate": rate, "skip": skip}


def _read_day(record, stored):
    validate_day(record, "day record " + str(record.get("date")))
    date = record["date"]
    for item in record["runs"]:
        run = stored.setdefault(item["run_id"], _new_run())
        run["date"] = min(run["date"] or date, date)
        expected = {e["runner_label"]: e["jobs_expected"] for e in item["labels"] if e["jobs_expected"] is not None}
        if expected:
            run["expected"] = expected
        run["pit"].update(item["pit_versions"])
        run["probe"].update(item["probe_versions"])
        for host in item["hosts"]:
            if len(host["rates"]) > host["jobs"]:
                raise PrivacyError("day record %s: a host has more rates than jobs" % date)
            rates = sorted(host["rates"]) + [None] * (host["jobs"] - len(host["rates"]))
            for rate in rates:
                run["jobs"].append(_stored_job(host["runner_label"], date, dict(host["facts"]), rate, None))
        for item_skip in item["skipped"]:
            for _ in range(item_skip["jobs"]):
                run["jobs"].append(_stored_job(item_skip["runner_label"], date, None, None, item_skip["reason"]))


def gather(dirs):
    """Read the folders. Return (census runs, campaign records).

    The merge with the daily records is at the run level. The new artifacts of a
    run replace the stored run when they hold as many jobs or more. If not (for
    example, some artifacts have expired), the stored run stays.
    """
    stored, fresh, plans, created, bench = {}, {}, {}, {}, []
    for record, kind, folder in find_units(dirs):
        if kind == "census":
            run_id, index, job = _census_job(record, folder)
            _put_job(fresh.setdefault(run_id, {}), index, job)
        elif kind == "plan":
            run_id, expected = _plan(record)
            plans[run_id] = expected
        elif kind == "run":
            run_id = check_string("run_id", str(record.get("run_id")))
            created[run_id] = check_string("date", record.get("created"))
        elif kind == "day":
            _read_day(record, stored)
        else:
            bench.append((record, folder))
    runs = {}
    for run_id in set(stored) | set(fresh) | set(plans) | set(created):
        run = _new_run()
        old = stored.get(run_id)
        by_index = fresh.get(run_id, {})
        new_jobs = [by_index[index] for index in sorted(by_index)]
        if old is not None:
            run["pit"].update(old["pit"])
            run["probe"].update(old["probe"])
        if old is not None and len(old["jobs"]) > len(new_jobs):
            run["jobs"] = old["jobs"]
        else:
            run["jobs"] = new_jobs
            for job in new_jobs:
                run["pit"].add(job["pit"])
                if job["probe"] is not None:
                    run["probe"].add(job["probe"])
        run["expected"] = plans.get(run_id) or (old["expected"] if old else None)
        job_dates = [job["date"] for job in new_jobs]
        run["date"] = created.get(run_id) or (old["date"] if old else None) or (min(job_dates) if job_dates else None)
        runs[run_id] = run
    return runs, bench


def _run_order(run_id):
    return (len(run_id), run_id)


def _received(run):
    counts = {}
    for job in run["jobs"]:
        counts[job["label"]] = counts.get(job["label"], 0) + 1
    return counts


def _coverage(expected, received):
    """One row for each label: the planned jobs, the jobs with an artifact, and the difference."""
    rows = []
    for label in sorted(set(received) | set(expected or {})):
        planned = None if expected is None else expected.get(label, 0)
        got = received.get(label, 0)
        rows.append({"runner_label": label, "jobs_expected": planned, "jobs_received": got,
                     "jobs_missing": None if planned is None else max(0, planned - got)})
    return rows


def collect(dirs):
    """Read the folders. Return (units, sources, skipped) with one unit for each job."""
    units, sources, skipped = [], {}, {}

    def skip(source, label, reason, count=1):
        key = (source, label, reason)
        skipped[key] = skipped.get(key, 0) + count

    runs, bench = gather(dirs)
    for run_id in sorted(runs, key=_run_order):
        run = runs[run_id]
        source = ("census", None, run_id)
        received = _received(run)
        info = sources[source] = {"artifacts": len(run["jobs"]), "jobs": 0, "pit": run["pit"],
                                  "probe": run["probe"], "coverage": _coverage(run["expected"], received)}
        for job in run["jobs"]:
            if job["facts"] is None:
                skip(source, job["label"], job["skip"])
                continue
            if run["date"] is None:
                skip(source, job["label"], "no date")
                continue
            facts = dict(job["facts"])
            facts["date"] = run["date"]
            units.append({"label": job["label"], "run_id": run_id, "facts": facts, "rate": job["rate"],
                          "source": source})
            info["jobs"] += 1
    _bench_units(bench, units, sources, skip)
    return units, sources, skipped


def _bench_units(bench, units, sources, skip):
    """Read the job.json records of campaign cells. The VM key counts the jobs; the output does not hold it."""
    seen = set()
    for record, folder in bench:
        run_id = check_string("run_id", str(record.get("run_id")))
        campaign = check_string("campaign", record.get("campaign"))
        window = record.get("window")
        window = None if window is None else check_int("window", window, 0, MAX_JOB_INDEX)
        label = check_string("runner_label", record.get("runner_label"))
        source = (campaign, window, run_id)
        entry = sources.setdefault(source, {"artifacts": 0, "jobs": 0, "pit": set(), "probe": set(),
                                            "coverage": None})
        entry["artifacts"] += 1
        record_date = record.get("date")
        record_date = None if record_date is None else check_string("date", str(record_date)[:10])
        snapshot = read_snapshot(os.path.join(folder, "pit.otlp.jsonl"))
        if snapshot is None:
            skip(source, label, "no snapshot")
            continue
        unit_key = (run_id, str((snapshot.get("timing") or {}).get("boot_ms")), (snapshot.get("cpu") or {}).get("model"))
        if unit_key in seen:
            skip(source, label, "same job again")
            continue
        try:
            facts = extract(snapshot)
        except PrivacyError:
            raise
        except ValueError:
            skip(source, label, "bad snapshot")
            continue
        seen.add(unit_key)
        facts["image_version"] = _image(facts, record)
        facts["date"] = record_date or facts["date"]
        if facts["date"] is None:
            skip(source, label, "no date")
            continue
        entry["jobs"] += 1
        if record.get("pit_version") is not None:
            entry["pit"].add(check_string("pit_version", record.get("pit_version")))
        probe = _probe(snapshot)
        if probe is not None:
            entry["probe"].add(probe)
        units.append({"label": label, "run_id": run_id, "facts": facts,
                      "rate": _rate(record.get("fsync_rate_start"), record.get("fsync_method", METHOD)),
                      "source": source})


def _run_record(run_id, run):
    """The daily record of one census run: counts, and the checked facts with the sorted rates.

    The record holds no job index and no other key of one job.
    """
    hosts, skipped = {}, {}
    for job in run["jobs"]:
        if job["facts"] is None:
            key = (job["label"], job["skip"])
            skipped[key] = skipped.get(key, 0) + 1
            continue
        key = json.dumps([job["label"], job["facts"]], sort_keys=True)
        host = hosts.setdefault(key, {"runner_label": job["label"], "facts": job["facts"], "jobs": 0, "rates": []})
        host["jobs"] += 1
        if job["rate"] is not None:
            host["rates"].append(job["rate"])
    for host in hosts.values():
        host["rates"].sort()
    return {
        "run_id": run_id,
        "status": "ok" if run["jobs"] else "no artifact",
        "labels": _coverage(run["expected"], _received(run)),
        "pit_versions": sorted(run["pit"]),
        "probe_versions": sorted(run["probe"]),
        "hosts": [hosts[key] for key in sorted(hosts)],
        "skipped": [{"runner_label": label, "reason": reason, "jobs": count}
                    for (label, reason), count in sorted(skipped.items())],
    }


def day_records(dirs):
    """Return {date: record}. Each census run is in the record of the date of its creation.

    The record has no time finer than the day. Campaign records (job.json) are not in it.
    """
    runs, _bench = gather(dirs)
    days = {}
    for run_id in sorted(runs, key=_run_order):
        run = runs[run_id]
        if run["date"] is None:
            continue
        record = days.setdefault(run["date"], {"schema": DAY_SCHEMA, "date": run["date"], "runs": []})
        record["runs"].append(_run_record(run_id, run))
    return days


def write_day_records(dirs, out_dir):
    """Merge the folders with the daily records in out_dir, and write one file for each day.

    The merge is at the run level (see gather). The same input gives the same
    files, byte for byte. All files are checked before the first file is written.
    """
    inputs = list(dirs) + ([out_dir] if os.path.isdir(out_dir) else [])
    texts = {}
    for date, record in sorted(day_records(inputs).items()):
        validate_day(record, "day record " + date)
        text = json.dumps(record, indent=1, sort_keys=True) + "\n"
        scan_text(text)
        texts[os.path.join(out_dir, date + ".json")] = text
    os.makedirs(out_dir, exist_ok=True)
    for name in sorted(os.listdir(out_dir)):
        path = os.path.join(out_dir, name)
        # A file whose runs all moved to the date of their creation.
        if DAY_FILE.match(name) and path not in texts and _load(path).get("schema") == DAY_SCHEMA:
            os.remove(path)
    for path, text in sorted(texts.items()):
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    return sorted(texts)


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


def _counts(units, field):
    counts = {}
    for u in units:
        key = json.dumps(u["facts"][field], sort_keys=True)
        counts[key] = counts.get(key, 0) + 1
    return counts


def _values(units):
    """Each value of each fact that is not in the host type key, with its job count, sorted."""
    return {field: [{"value": json.loads(key), "jobs": n} for key, n in sorted(_counts(units, field).items())]
            for field in VALUE_FIELDS}


def _most(units, field):
    """The most frequent value of a fact. A tie gives the first value in sort order."""
    counts = _counts(units, field)
    return json.loads(min(counts, key=lambda key: (-counts[key], key)))


def _host_type(ident, key, units, label_jobs, runs_total):
    by_run = {}
    for u in units:
        by_run[u["run_id"]] = by_run.get(u["run_id"], 0) + 1
    metric = fsync_metric(units)
    seen = {"jobs": len(units), "share": round(len(units) / label_jobs, 4)}
    seen.update(_first_last([u["facts"]["date"] for u in units]))
    seen["by_source"] = [{"run_id": r, "jobs": by_run[r], "of": runs_total[r]} for r in sorted(by_run, key=_run_order)]
    resolutions = {u["facts"]["clock_resolution_ms"] for u in units} - {None}
    # The single fields show the most frequent value. "values" holds each value with its count.
    return {
        "id": ident,
        "arch": _most(units, "arch"),
        "cpu": _most(units, "cpu"),
        "memory_gib": key[3],
        "swap_mb": sorted({u["facts"]["swap_mb"] for u in units}),
        "disks": _most(units, "disks"),
        "root_fs": _most(units, "root_fs"),
        "hypervisor": key[5],
        "dmi": _most(units, "dmi"),
        "kernel_releases": sorted({u["facts"]["kernel_release"] for u in units}),
        "clock": {
            "resolution_ms": sorted(resolutions),
            "clocksource": sorted({u["facts"]["clocksource"] for u in units}),
        },
        "values": _values(units),
        "seen": seen,
        "metrics": {
            "fsync_rate": metric,
            "fsync_call_ms": {
                "label": "derived", "formula": CALL_FORMULA,
                "value": round(1000 / metric["p50"], 4) if metric["p50"] else None,
            },
        },
    }


def _label_coverage(sources):
    """{label: (expected, received, missing)} over the census runs with a known plan."""
    totals = {}
    for info in sources.values():
        for row in info["coverage"] or []:
            if row["jobs_expected"] is None:
                continue
            old = totals.get(row["runner_label"], (0, 0, 0))
            totals[row["runner_label"]] = (old[0] + row["jobs_expected"], old[1] + row["jobs_received"],
                                           old[2] + row["jobs_missing"])
    return totals


def _label_entry(label, mine, coverage):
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
    planned = coverage.get(label)
    entry = {"runner_label": label, "jobs": len(mine),
             "jobs_expected": planned[0] if planned else None, "jobs_missing": planned[2] if planned else None}
    entry.update(_first_last([u["facts"]["date"] for u in mine]))
    entry.update({"image_versions": dict(sorted(images.items())), "host_types": types, "comparisons": comps})
    return entry


def build(dirs, generated_at=None, bench_commit=None, repo=None):
    repo = repo or os.environ.get("GITHUB_REPOSITORY", "pitcrew-ci/bench")
    units, sources, skipped = collect(dirs)
    coverage = _label_coverage(sources)
    entries = [_label_entry(label, [u for u in units if u["label"] == label], coverage)
               for label in sorted({u["label"] for u in units})]
    labels = [e for e in entries if not e["runner_label"].startswith("macos")]
    macos = [e for e in entries if e["runner_label"].startswith("macos")]
    no_snapshot = {}
    for (_s, label, reason), count in skipped.items():
        if reason == "no snapshot":
            no_snapshot[label] = no_snapshot.get(label, 0) + count
    src_list = []
    for source in sorted(sources, key=lambda s: (s[0], str(s[1]), _run_order(s[2]))):
        campaign, window, run_id = source
        info = sources[source]
        dates = [u["facts"]["date"] for u in units if u["source"] == source]
        rows = [r for r in info["coverage"] or [] if r["jobs_expected"] is not None]
        src_list.append({
            "campaign": campaign, "window": window, "run_id": run_id,
            "run_url": "https://github.com/%s/actions/runs/%s" % (repo, run_id),
            "status": "ok" if info["artifacts"] else "no artifact",
            "date_first": min(dates) if dates else None, "date_last": max(dates) if dates else None,
            "pit_versions": sorted(info["pit"]), "probe_versions": sorted(info["probe"]),
            "artifacts": info["artifacts"], "jobs": info["jobs"],
            "jobs_expected": sum(r["jobs_expected"] for r in rows) if rows else None,
            "jobs_missing": sum(r["jobs_missing"] for r in rows) if rows else None,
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
        "macos": {"note": MACOS_NOTE, "labels": macos},
        "no_snapshot": [{"runner_label": l, "jobs": c} for l, c in sorted(no_snapshot.items())],
        "coverage": [{"runner_label": l, "jobs_expected": e, "jobs_received": r, "jobs_missing": m}
                     for l, (e, r, m) in sorted(coverage.items())],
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
    """Build the index, check each field and scan the text, then write the file. A failed check writes nothing."""
    index = build(dirs, **kwargs)
    validate_index(index)
    text = json.dumps(index, indent=1) + "\n"
    scan_text(text)
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write(text)
