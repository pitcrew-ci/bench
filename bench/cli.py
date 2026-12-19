# SPDX-License-Identifier: Apache-2.0
"""Command line entry of the bench harness."""
import argparse
import json
import sys

from bench import order as order_mod

STUBS = {}


def not_implemented(args):
    print("not implemented: " + args.command, file=sys.stderr)
    return 2


def cmd_order(args):
    variants = args.variants.split(",")
    print(json.dumps(order_mod.mirrored(variants, args.blocks, args.seed), indent=1))
    return 0


def cmd_run(args):
    from bench import runner

    return runner.run_cell(
        args.cell,
        args.out,
        args.campaign,
        args.window,
        args.job_index,
        local=args.local,
        keep_runs=args.keep_runs,
    )


def cmd_qualify(args):
    """Run the gate of one cell: the prepare step and some runs of the off variant."""
    import os

    from bench import otlp, runner

    out = os.path.abspath(args.out)
    code = runner.run_cell(
        args.cell, out, "qualify", "0", "1", local=args.local, only_variants=["off"], blocks=args.runs
    )
    lines = ["| Run | Seconds | Status |", "| --- | --- | --- |"]
    spans = os.path.join(out, "bench.otlp.jsonl")
    rows = otlp.read_runs(spans) if os.path.exists(spans) else []
    for number, row in enumerate(rows, start=1):
        lines.append("| %d | %.1f | %s |" % (number, row["duration_s"], row.get("status", "")))
    text = "\n".join(lines) + "\n"
    print(text)
    if args.summary:
        with open(args.summary, "a", encoding="utf-8") as handle:
            handle.write("## Gate of " + os.path.basename(args.cell) + "\n\n" + text)
    bad = [r for r in rows if r.get("status") != "ok"]
    return 1 if code or bad or len(rows) < args.runs else 0


def cmd_step_span(args):
    from bench import runner, stepspan

    stepspan.record(
        args.out, args.campaign, args.window, args.job_index, args.suite, args.cell, args.variant,
        args.start_ns, args.end_ns, args.status, runner.load_lock(),
    )
    return 0


def cmd_aggregate(args):
    from bench import aggregate

    aggregate.aggregate(args.in_dir, args.campaign, args.out, args.archive, args.collect)
    return 0


def cmd_stats(args):
    import json
    import os

    from bench import stats

    kinds = {}
    baselines = {}
    if args.cells and os.path.exists(args.cells):
        with open(args.cells, encoding="utf-8") as handle:
            cells = json.load(handle)
        kinds = {c["id"]: c["kind"] for c in cells}
        baselines = {c["id"]: c["baseline"] for c in cells if c.get("baseline")}
    stats.write_summary(args.samples, args.out, kinds, args.resamples, args.seed, baselines)
    return 0


def cmd_render(args):
    from bench import render

    render.render_all(args.cells, args.results, args.out)
    return 0


def cmd_census(args):
    from bench import census

    census.write(args.out, args.run_id, args.job_index, args.label, args.pit_version, args.run_attempt)
    return 0


def cmd_runner_index(args):
    from bench import runner_index

    try:
        runner_index.write(args.dirs, args.out)
    except runner_index.PrivacyError as error:
        print("runner-index: " + str(error), file=sys.stderr)
        return 1
    return 0


def cmd_census_day(args):
    from bench import runner_index

    try:
        paths = runner_index.write_day_records(args.dirs, args.out_dir)
    except runner_index.PrivacyError as error:
        print("census-day: " + str(error), file=sys.stderr)
        return 1
    print("census-day: wrote %d day records" % len(paths))
    return 0


def cmd_side_by_side(args):
    from bench import sidebyside

    summary = sidebyside.collect(args.campaign, args.out)
    if summary is None:
        print("side-by-side: no run of the campaign " + args.campaign)
        return 0
    pairs = sum(p["n"] for p in summary["projects"])
    print("side-by-side: %d runs, %d pairs" % (len(summary["runs"]), pairs))
    return 0


def cmd_check(args):
    from bench import check

    return check.run(args.what)


def build_parser():
    parser = argparse.ArgumentParser(prog="bench", description="PitCrew bench harness")
    sub = parser.add_subparsers(dest="command", metavar="command")

    p = sub.add_parser("order", help="Print the mirrored run order.")
    p.add_argument("--seed", required=True)
    p.add_argument("--variants", required=True, help="comma separated variant IDs")
    p.add_argument("--blocks", type=int, default=1)
    p.set_defaults(func=cmd_order)

    p = sub.add_parser("run", help="Run one cell in one job.")
    p.add_argument("--cell", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--campaign", required=True)
    p.add_argument("--window", type=int, required=True)
    p.add_argument("--job-index", type=int, required=True, dest="job_index")
    p.add_argument("--local", action="store_true")
    p.add_argument("--keep-runs", action="store_true", dest="keep_runs")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("qualify", help="Run the gate of one cell of suite R.")
    p.add_argument("--cell", required=True)
    p.add_argument("--runs", type=int, default=5)
    p.add_argument("--out", default="out/qualify")
    p.add_argument("--summary", default=None)
    p.add_argument("--local", action="store_true")
    p.set_defaults(func=cmd_qualify)

    p = sub.add_parser("step-span", help="Record the wall time of a workflow step.")
    p.add_argument("--out", required=True)
    p.add_argument("--campaign", required=True)
    p.add_argument("--window", type=int, required=True)
    p.add_argument("--job-index", type=int, required=True, dest="job_index")
    p.add_argument("--suite", default="T")
    p.add_argument("--cell", required=True)
    p.add_argument("--variant", required=True)
    p.add_argument("--start-ns", type=int, required=True, dest="start_ns")
    p.add_argument("--end-ns", type=int, default=None, dest="end_ns")
    p.add_argument("--status", default="ok", choices=["ok", "failed"])
    p.set_defaults(func=cmd_step_span)

    p = sub.add_parser("aggregate", help="Aggregate the artifacts of a campaign.")
    p.add_argument("--in", required=True, dest="in_dir")
    p.add_argument("--campaign", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--archive", default=None, help="raw archive for the SHA-256 sum")
    p.add_argument("--collect", default=None, help="report of scripts/collect.sh (collect.json)")
    p.set_defaults(func=cmd_aggregate)

    p = sub.add_parser("stats", help="Compute the statistics of a campaign.")
    p.add_argument("--samples", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--cells", default="cells/cells.json")
    p.add_argument("--resamples", type=int, default=10000)
    p.add_argument("--seed", type=int, default=20261203)
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("render", help="Render the documentation pages.")
    p.add_argument("--cells", default="cells/cells.json")
    p.add_argument("--results", default="results")
    p.add_argument("--out", default="docs/generated/benchmarks")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("census", help="Write the census record of one job.")
    p.add_argument("--out", required=True)
    p.add_argument("--run-id", required=True, dest="run_id")
    p.add_argument("--run-attempt", default="1", dest="run_attempt")
    p.add_argument("--job-index", type=int, required=True, dest="job_index")
    p.add_argument("--label", required=True)
    p.add_argument("--pit-version", required=True, dest="pit_version")
    p.set_defaults(func=cmd_census)

    p = sub.add_parser("runner-index", help="Build results/runner-index.json from artifact folders.")
    p.add_argument("dirs", nargs="+")
    p.add_argument("--out", default="results/runner-index.json")
    p.set_defaults(func=cmd_runner_index)

    p = sub.add_parser("census-day", help="Write the compact daily census records from artifact folders.")
    p.add_argument("dirs", nargs="+")
    p.add_argument("--out-dir", default="results/census", dest="out_dir")
    p.set_defaults(func=cmd_census_day)

    p = sub.add_parser("side-by-side", help="Collect the runs of suite P.")
    p.add_argument("--campaign", required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(func=cmd_side_by_side)

    p = sub.add_parser("check", help="Check pins and cells.")
    p.add_argument("what", choices=["pins", "cells", "presets", "upstreams"])
    p.set_defaults(func=cmd_check)

    for name, text in STUBS.items():
        p = sub.add_parser(name, help=text, description=text)
        p.set_defaults(func=not_implemented)
    return parser


def main(argv=None):
    parser = build_parser()
    args, _ = parser.parse_known_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    return args.func(args)
