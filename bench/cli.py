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


def cmd_aggregate(args):
    from bench import aggregate

    aggregate.aggregate(args.in_dir, args.campaign, args.out, args.archive)
    return 0


def cmd_stats(args):
    import json
    import os

    from bench import stats

    kinds = {}
    if args.cells and os.path.exists(args.cells):
        with open(args.cells, encoding="utf-8") as handle:
            kinds = {c["id"]: c["kind"] for c in json.load(handle)}
    stats.write_summary(args.samples, args.out, kinds, args.resamples, args.seed)
    return 0


def cmd_render(args):
    from bench import render

    render.render_all(args.cells, args.results, args.out)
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

    p = sub.add_parser("aggregate", help="Aggregate the artifacts of a campaign.")
    p.add_argument("--in", required=True, dest="in_dir")
    p.add_argument("--campaign", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--archive", default=None, help="raw archive for the SHA-256 sum")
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

    p = sub.add_parser("check", help="Check pins and cells.")
    p.add_argument("what", choices=["pins", "cells", "presets"])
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
