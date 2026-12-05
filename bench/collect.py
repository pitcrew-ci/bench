# SPDX-License-Identifier: Apache-2.0
"""Helpers of scripts/collect.sh: pick the artifacts of a run, write the report, write the PR text.

A re-run of the failed jobs of a workflow run also re-runs each job that depends on a failed
job. Then the run holds more than one artifact with the same name, one for each attempt.
`gh run download` keeps one artifact of each name, and it does not say which. Thus collect
lists the artifacts through the API and keeps the newest artifact of each name.
"""
import json
import sys

PREFIX = "bench-"


def pick(rows):
    """Return the newest bench artifact of each name.

    rows are artifacts of one run as the API gives them (id, name, created_at, expired).
    The newest artifact has the latest created_at. When two artifacts have the same time,
    the artifact with the highest id is the newest. The result has the kept artifacts
    (sorted by name), the counts, and the names of kept artifacts that are expired.
    """
    bench = [row for row in rows if row["name"].startswith(PREFIX)]
    newest = {}
    for row in bench:
        key = (row["created_at"], int(row["id"]))
        old = newest.get(row["name"])
        if old is None or key > (old["created_at"], int(old["id"])):
            newest[row["name"]] = row
    keep = [newest[name] for name in sorted(newest)]
    return {
        "keep": keep,
        "bench_artifacts": len(bench),
        "unique_names": len(keep),
        "superseded": len(bench) - len(keep),
        "expired": [row["name"] for row in keep if row["expired"]],
    }


def _read_lines(path):
    with open(path, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def cmd_pick(listing, out):
    """Write the kept artifacts to out as "<id> <name>" lines; print the counts as one line."""
    picked = pick(_read_lines(listing))
    with open(out, "w", encoding="utf-8") as handle:
        for row in picked["keep"]:
            handle.write("%s %s\n" % (row["id"], row["name"]))
    print(picked["bench_artifacts"], picked["unique_names"], picked["superseded"], len(picked["expired"]))
    for name in picked["expired"]:
        print("collect: the artifact %s is expired" % name, file=sys.stderr)
    return 0


def cmd_report(runs_path, out):
    """Write the collect report (JSON) from the lines of runs_path (one JSON object per run)."""
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"runs": _read_lines(runs_path)}, handle, indent=1)
        handle.write("\n")
    return 0


def pr_body(manifest):
    """Return the text of the results pull request."""
    runs = manifest.get("runs", [])
    lines = [
        "Results of the campaign %s. Check that each number has its label, that no cell is "
        "missing, and that no private name is present." % manifest["campaign"],
        "",
        "Artifacts: %d. Samples: %d." % (manifest["artifacts"], manifest["samples"]),
        "",
    ]
    if runs:
        lines += [
            "Collect keeps the newest artifact of each name in a run. A re-run of failed jobs makes "
            "more than one artifact with the same name. Collect drops the older artifacts "
            "(superseded duplicates).",
            "",
            "| Run | Title | Attempt | Conclusion | Bench artifacts | Downloaded | Superseded duplicates dropped |",
            "| --- | --- | --- | --- | --- | --- | --- |",
        ]
        for run in runs:
            lines.append(
                "| %s | %s | %s | %s | %s | %s | %s |"
                % (run["run_id"], run["title"], run["attempt"], run["conclusion"],
                   run["bench_artifacts"], run["downloaded"], run["superseded"])
            )
        lines.append("")
    bad = [run for run in runs if run["conclusion"] != "success"]
    if bad:
        lines += ["Runs with a conclusion that is not success:", ""]
        lines += ["- %s (%s): %s" % (run["run_id"], run["title"], run["conclusion"]) for run in bad]
        lines.append("")
    else:
        lines += ["Runs with a conclusion that is not success: none.", ""]
    skipped = manifest.get("skipped", [])
    if skipped:
        lines += ["Skipped artifacts:", ""]
        lines += ["- %s: %s" % (item["folder"], item["reason"]) for item in skipped]
        lines.append("")
    else:
        lines += ["Skipped artifacts: none.", ""]
    return "\n".join(lines)


def cmd_pr_body(manifest_path):
    with open(manifest_path, encoding="utf-8") as handle:
        sys.stdout.write(pr_body(json.load(handle)))
    return 0


def main(argv):
    usage = "usage: python3 -m bench.collect pick LIST OUT | report RUNS OUT | pr-body MANIFEST"
    if len(argv) == 3 and argv[0] == "pick":
        return cmd_pick(argv[1], argv[2])
    if len(argv) == 3 and argv[0] == "report":
        return cmd_report(argv[1], argv[2])
    if len(argv) == 2 and argv[0] == "pr-body":
        return cmd_pr_body(argv[1])
    print(usage, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
