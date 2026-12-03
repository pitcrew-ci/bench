# SPDX-License-Identifier: Apache-2.0
"""Write and read the raw run spans as OTLP JSON lines."""
import json
import os
import secrets

SCHEMA_URL = "https://opentelemetry.io/schemas/1.45.0"
SPAN_NAME = "pitcrew.bench.run"
PREFIX = "pitcrew.bench."


def _value(value):
    if isinstance(value, bool):
        return {"boolValue": value}
    if isinstance(value, int):
        return {"intValue": str(value)}
    if isinstance(value, float):
        return {"doubleValue": value}
    return {"stringValue": str(value)}


def _attrs(mapping):
    return [{"key": k, "value": _value(v)} for k, v in mapping.items() if v is not None]


def _plain(value):
    if "boolValue" in value:
        return value["boolValue"]
    if "intValue" in value:
        return int(value["intValue"])
    if "doubleValue" in value:
        return float(value["doubleValue"])
    return value.get("stringValue")


def write_run(path, resource, span):
    """Append one ExportTraceServiceRequest line.

    resource: a dict of resource attributes.
    span: a dict with start_ns, end_ns, attributes and an optional ok flag.
    """
    record = {
        "traceId": secrets.token_hex(16),
        "spanId": secrets.token_hex(8),
        "name": SPAN_NAME,
        "kind": 1,
        "startTimeUnixNano": str(span["start_ns"]),
        "endTimeUnixNano": str(span["end_ns"]),
        "attributes": _attrs(span["attributes"]),
        "status": {"code": 1 if span.get("ok", True) else 2},
    }
    request = {
        "resourceSpans": [
            {
                "resource": {"attributes": _attrs(resource)},
                "scopeSpans": [{"scope": {"name": "pitcrew-bench"}, "spans": [record]}],
                "schemaUrl": SCHEMA_URL,
            }
        ]
    }
    line = json.dumps(request, separators=(",", ":")) + "\n"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    try:
        os.write(fd, line.encode("utf-8"))
    finally:
        os.close(fd)


def read_runs(path):
    """Return one flat dict for each span: the attributes and duration_s."""
    runs = []
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            for rs in json.loads(line).get("resourceSpans", []):
                res = {}
                for a in rs.get("resource", {}).get("attributes", []):
                    if a["key"].startswith(PREFIX):
                        res[a["key"][len(PREFIX):]] = _plain(a["value"])
                for ss in rs.get("scopeSpans", []):
                    for sp in ss.get("spans", []):
                        row = dict(res)
                        for a in sp.get("attributes", []):
                            key = a["key"]
                            if key.startswith(PREFIX):
                                key = key[len(PREFIX):]
                            row[key] = _plain(a["value"])
                        start = int(sp["startTimeUnixNano"])
                        end = int(sp["endTimeUnixNano"])
                        row["duration_s"] = (end - start) / 1e9
                        runs.append(row)
    return runs
