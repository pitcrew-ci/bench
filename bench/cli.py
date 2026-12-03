# SPDX-License-Identifier: Apache-2.0
"""Command line entry of the bench harness."""
import argparse
import sys

COMMANDS = {
    "order": "Print the mirrored run order of a cell.",
    "run": "Run one cell in one job.",
    "aggregate": "Aggregate the artifacts of a campaign.",
    "stats": "Compute the statistics of a campaign.",
    "render": "Render the documentation pages.",
    "check": "Check pins and cells.",
}


def not_implemented(args):
    print("not implemented: " + args.command, file=sys.stderr)
    return 2


def build_parser():
    parser = argparse.ArgumentParser(prog="bench", description="PitCrew bench harness")
    sub = parser.add_subparsers(dest="command", metavar="command")
    for name, text in COMMANDS.items():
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
